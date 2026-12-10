"""Run named branches independently; never silently reset a device."""
import hashlib
import json
from pathlib import Path
from .engine import RunSpec, execute
from .adb import inspect_apk,serial_name
SCENARIOS=("baseline","background_resume","process_restart")

def campaign(store,bridge,apk,branches,authorized,cancel=None,notify=lambda _:None):
    if not authorized:raise ValueError("Explicit authorization required for all disposable emulators")
    if not isinstance(branches,list) or not 2<=len(branches)<=6:raise ValueError("Choose 2–6 independent branches")
    apk=Path(apk).resolve();package=inspect_apk(apk)
    with apk.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    specs=[];serials=set()
    for branch in branches:
        if set(branch)!={"serial","scenario","expected_text"}:raise ValueError("Each branch requires serial, scenario, expected_text")
        serial=serial_name(branch["serial"])
        if serial in serials or not serial.startswith("emulator-"):raise ValueError("Each branch needs a distinct disposable emulator")
        if branch["scenario"] not in SCENARIOS:raise ValueError("Unsupported scenario")
        if not branch["expected_text"]:raise ValueError("Each branch requires explicit expected text")
        serials.add(serial)
        spec=RunSpec(serial,package,str(apk),1,42,True,branch["expected_text"],True,branch["scenario"])
        spec.validate();specs.append(spec)
    results=[]
    for spec in specs:
        if cancel and cancel.is_set():
            results.append({"serial":spec.serial,"scenario":spec.scenario,"status":"not_run"});continue
        try:
            run=execute(spec,store,bridge,cancel,notify,expected_apk_digest=digest)
            report=store.report(run)
            verdicts=[e["payload"]["outcome"] for e in report["events"] if e["kind"]=="verdict"]
            results.append({"run":run,"serial":spec.serial,"scenario":spec.scenario,
                            "status":report["run"]["state"],"verdicts":verdicts,
                            "evidence_integrity":report["evidence_integrity"]})
        except Exception as exc:
            results.append({"serial":spec.serial,"scenario":spec.scenario,"status":"inconclusive","reason":str(exc)[:500]})
    return {"schema":1,"package":package,"apk_sha256":digest,"branches":results,
            "scope":"Independent fresh installs; device and backend state may differ. Not equivalent snapshots."}
