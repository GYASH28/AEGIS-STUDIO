"""Replay only locally recorded, verified traces on a dedicated test emulator.

A matching trace is not a guarantee of equivalent internal or backend state.
"""
from dataclasses import dataclass
import hashlib
from pathlib import Path
from .adb import package_name, serial_name
from .engine import RunSpec, execute

@dataclass(frozen=True)
class ReplayAction:
    source_state: str
    resource: str
    label: str
    x: int
    y: int

def recorded_actions(report):
    if not report["evidence_integrity"] or report.get("ledger_integrity")=="mismatch" or report["run"]["state"]=="running":
        raise ValueError("Replay requires a completed, integrity-checked source run")
    result=[]
    for event in report["events"]:
        if event["kind"]!="action":continue
        p=event["payload"]
        if p["type"] in ("launch","fresh_install"):continue
        if p["type"]!="tap":raise ValueError("Unsupported recorded action")
        result.append(ReplayAction(p["source_state"],p["resource"],p["label"],p["x"],p["y"]))
    if not result or len(result)>25:
        raise ValueError("Replay requires 1–25 recorded taps")
    return tuple(result)

def replay(store, bridge, source, serial, apk, authorized, cancel=None, notify=lambda _:None):
    serial_name(serial)
    if not authorized or not serial.startswith("emulator-"):
        raise ValueError("Replay is restricted to an explicitly authorized disposable emulator")
    report=store.report(source);run=report["run"];spec=run["spec"]
    package_name(run["package"])
    if spec.get("scenario","baseline")!="baseline":raise ValueError("Replay currently supports baseline traces only")
    digest=spec.get("apk_sha256")
    if not digest:raise ValueError("Source run has no verified APK digest")
    with Path(apk).open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
            raise ValueError("APK bytes do not match the source run")
    identity=next((e["payload"] for e in report["events"] if e["kind"]=="device"),None)
    if not identity or not identity.get("fingerprint"):
        raise ValueError("Source device identity unavailable")
    actions=recorded_actions(report)
    new=RunSpec(serial,run["package"],str(apk),len(actions),spec.get("seed",42),True,
                spec.get("expected_text"),True)
    return execute(new,store,bridge,cancel,notify,replay_actions=actions,
                   source_run=source,expected_device=identity,
                   expected_apk_digest=digest)
