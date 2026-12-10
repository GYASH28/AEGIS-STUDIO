"""Checkpoint branching on a specifically authorized, disposable Android AVD.

Restores guest state, not external services. A failed restore stops the campaign.
"""
import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path
from .adb import CHECKPOINT_NAME, inspect_apk, serial_name, BridgeError
from .engine import RunSpec,_execute
from .ownership import device_lock, mark_recovery, clear_recovery, recovery_path

SCENARIOS={"baseline","background_resume","process_restart"}

def console(bridge,serial,verb,name):
    if not re.fullmatch(r"emulator-\d+",serial_name(serial)) or not CHECKPOINT_NAME.fullmatch(name) or verb not in ("save","load","delete"):
        raise ValueError("Invalid dedicated emulator snapshot operation")
    response=bridge.device(serial,["emu","avd","snapshot",verb,name],timeout=180)
    if "KO:" in response or not any(line.strip()=="OK" for line in response.splitlines()):
        raise BridgeError("Snapshot "+verb+" not confirmed: "+response[:400])
    return response

class RestoreTimeout(BridgeError):
    pass


def ready_after_restore(bridge, serial, avd, identity, package, checkpoint, *, timeout=90):
    """Poll transient ADB failures under one deadline and verify guest rollback."""
    started = time.monotonic()
    deadline = started + timeout
    attempts = 0
    reconnected = False
    last_problem = "no probe completed"

    def remaining(calls=1):
        budget = deadline - time.monotonic()
        if budget <= 0:
            raise RestoreTimeout(f"Restore readiness timed out after {attempts} probes: {last_problem}")
        return min(5, budget / calls)

    while True:
        remaining()
        attempts += 1
        try:
            status = next((d.state for d in bridge.devices(timeout=remaining()) if d.serial == serial), "missing")
            if status == "offline" and not reconnected and time.monotonic() - started >= 3:
                if bridge.avd_name(serial, timeout=remaining()) != avd:
                    raise ValueError("Emulator AVD changed during restore")
                reconnected = True
                bridge.reconnect_emulator(serial, timeout=remaining())
                raise BridgeError("Requested reconnect for the offline emulator transport")
            if status != "device":
                raise BridgeError(f"ADB transport is {status}")
            bridge.ready(serial, timeout=remaining(2))
            if bridge.avd_name(serial, timeout=remaining()) != avd:
                raise ValueError("Emulator AVD changed during restore")
            observed = bridge.identity(serial, timeout=remaining(3))
            if not all(observed.get(k) for k in ("api", "fingerprint")):
                raise BridgeError("Restored Android build identity unavailable")
            if any(observed[k] != identity[k] for k in ("api", "fingerprint")):
                raise ValueError("Restored emulator build identity changed")
            if bridge.installed(serial, package, timeout=remaining()):
                raise ValueError("Checkpoint restore did not remove target package")
            if bridge.checkpoint_marker(serial, checkpoint, timeout=remaining()):
                raise ValueError("Checkpoint restore did not roll back the guest marker")
            return {"attempts": attempts, "reconnect_requested": reconnected,
                    "elapsed_seconds": round(time.monotonic() - started, 3)}
        except RestoreTimeout:
            raise
        except BridgeError as exc:
            last_problem = str(exc)[:300]
            time.sleep(min(1, remaining()))


def validate_branches(branches):
    if not isinstance(branches,list) or not 2<=len(branches)<=6:raise ValueError("Choose 2–6 snapshot branches")
    names=set()
    for b in branches:
        if not isinstance(b,dict) or set(b)!={"name","scenario","expected_text"}:raise ValueError("Branch requires name, scenario and expected_text")
        if not isinstance(b["name"],str) or not 1<=len(b["name"])<=80 or b["name"] in names:raise ValueError("Unique branch names required")
        if b["scenario"] not in SCENARIOS or not isinstance(b["expected_text"],str) or not b["expected_text"].strip() or len(b["expected_text"])>256:raise ValueError("Invalid branch scenario or expectation")
        names.add(b["name"])

def persist(path,data):
    temp=path.with_suffix("."+uuid.uuid4().hex+".tmp")
    try:
        with temp.open("x",encoding="utf-8") as stream:
            json.dump(data,stream,indent=2);stream.flush();os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)

def snapshot_campaign(store,bridge,serial,apk,branches,authorized,cancel=None,notify=lambda _:None,
                      inspector=inspect_apk,runner=_execute,lock_root=None):
    if not authorized or not re.fullmatch(r"emulator-\d+",serial_name(serial)):
        raise ValueError("Explicit authorization for destructive restores on a dedicated disposable AVD required")
    validate_branches(branches)
    apk=Path(apk).resolve();package=inspector(apk)
    with apk.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    name="aegis_"+uuid.uuid4().hex
    directory=store.root/"snapshot-campaigns";directory.mkdir(mode=0o700,exist_ok=True)
    path=directory/(name+".json")
    report={"schema":1,"checkpoint":name,"serial":serial,"package":package,"apk_sha256":digest,
            "state":"preflight","branches":[{**b,"status":"not_run"} for b in branches],
            "scope":"Sequential guest checkpoint restore; external services, network and host state are not restored."}
    def update(state):
        report["state"]=state;persist(path,report)
    with device_lock(serial,lock_root):
        bridge.ready(serial)
        if any(r["serial"]==serial and r["state"]=="running" for r in store.runs()):
            raise ValueError("Recover the unfinished run before restoring a checkpoint")
        # Refuse unfinished snapshot campaigns in this workspace.
        for old in directory.glob("aegis_*.json"):
            previous=json.loads(old.read_text())
            if previous.get("serial")==serial and previous.get("state") not in ("preflight", "completed", "recovered"):
                raise ValueError("Unfinished checkpoint campaign: inspect "+old.name+" and recover manually")
        if bridge.installed(serial,package):raise ValueError("Target package must be absent at checkpoint")
        identity = bridge.identity(serial)
        if not all(identity.get(key) for key in ("api", "fingerprint")):
            raise ValueError("Device build identity unavailable")
        avd = bridge.avd_name(serial)
        report.update(device=identity, avd=avd, restores=[])
        update("preflight")
        mark_recovery(serial, name, path, lock_root)
        checkpoint_may_exist = False

        def restore(stage):
            update(stage)
            if bridge.avd_name(serial) != avd:
                raise ValueError("Emulator AVD changed before restore")
            if not bridge.checkpoint_marker(serial, name, create=True):
                raise BridgeError("Guest rollback marker could not be verified before restore")
            console(bridge, serial, "load", name)
            evidence = ready_after_restore(bridge, serial, avd, identity, package, name)
            report["restores"].append({"stage": stage, **evidence})

        try:
            update("saving")
            checkpoint_may_exist = True
            console(bridge, serial, "save", name)
            update("checkpoint_saved")
            for branch in report["branches"]:
                if cancel and cancel.is_set():
                    break
                restore("restoring")
                update("executing")
                spec=RunSpec(serial,package,str(apk),1,42,True,branch["expected_text"],True,branch["scenario"])
                rid=runner(spec,store,bridge,cancel,notify,inspector=inspector,
                           expected_device=identity,expected_apk_digest=digest)
                result=store.report(rid)
                branch.update(run=rid,status=result["run"]["state"],evidence_integrity=result["evidence_integrity"],
                              ledger_integrity=result.get("ledger_integrity"),verdicts=[e["payload"]["outcome"] for e in result["events"] if e["kind"]=="verdict"])
                update("branch_recorded")
            restore("final_restore")
            update("deleting_checkpoint")
            if bridge.avd_name(serial) != avd:
                raise ValueError("Emulator AVD changed before checkpoint deletion")
            console(bridge, serial, "delete", name)
            checkpoint_may_exist = False
            report["cancelled"] = bool(cancel and cancel.is_set())
            update("completed")
            clear_recovery(serial, lock_root)
        except Exception as exc:
            report["reason"] = str(exc)[:1000]
            report["failed_stage"] = report["state"]
            report["checkpoint_may_exist"] = checkpoint_may_exist
            update("recovery_required")
    return report

def acknowledge_reset(store,bridge,serial,confirmed,lock_root=None):
    """Operator confirms manual reset and removes a quarantine only after verifying the target is absent."""
    if not confirmed or not re.fullmatch(r"emulator-\d+",serial_name(serial)):
        raise ValueError("Explicit confirmation of a manually reset disposable emulator is required")
    with device_lock(serial,lock_root,allow_recovery=True):
        marker=recovery_path(serial,lock_root)
        if not marker.is_file():raise ValueError("No outstanding checkpoint quarantine")
        data=json.loads(marker.read_text(encoding="utf-8"))
        journal=Path(data["journal"]).resolve()
        directory=(store.root/"snapshot-campaigns").resolve()
        if journal.parent!=directory or journal.name!=data["checkpoint"]+".json":
            raise ValueError("Open the original workspace to acknowledge checkpoint recovery")
        report=json.loads(journal.read_text(encoding="utf-8"))
        if report["serial"]!=serial or report["checkpoint"]!=data["checkpoint"]:raise ValueError("Recovery journal mismatch")
        bridge.ready(serial)
        if report.get("avd") and bridge.avd_name(serial) != report["avd"]:
            raise ValueError("Recovery requires the original disposable AVD")
        if bridge.installed(serial,report["package"]):raise ValueError("Target remains installed; reset emulator manually")
        if report.get("avd") and bridge.checkpoint_marker(serial, report["checkpoint"]):
            raise ValueError("Checkpoint marker remains in the guest; reset emulator manually")
        if any(r["serial"]==serial and r["state"]=="running" for r in store.runs()):
            raise ValueError("Unfinished runs require recovery before acknowledgement")
        report["state"]="recovered";report["recovery_note"]="Operator confirmed manual reset; target absence verified; no automatic checkpoint deletion"
        persist(journal,report);clear_recovery(serial,lock_root)
        return report
