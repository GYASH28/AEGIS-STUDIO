"""Portable, explicitly scoped external tool adapters."""
import hashlib
import json
import tempfile
import uuid
from pathlib import Path
import xml.etree.ElementTree as ET
from .adb import serial_name,package_name,BridgeError
from .ownership import device_lock

def parse_junit(raw):
    if len(raw)>8*1024*1024 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("Unsafe or oversized XML")
    try:root=ET.fromstring(raw)
    except ET.ParseError as exc:raise ValueError("Invalid JUnit XML") from exc
    if root.tag not in ("testsuite","testsuites"):raise ValueError("Expected JUnit test suite")
    cases=[]
    for node in root.iter("testcase"):
        status="error" if node.find("error") is not None else "failed" if node.find("failure") is not None else "skipped" if node.find("skipped") is not None else "passed"
        cases.append({"class":node.get("classname","")[:500],"name":node.get("name","")[:500],"status":status})
        if len(cases)>10000:raise ValueError("Test-case count exceeds import budget")
    return {"schema":1,"sha256":hashlib.sha256(raw).hexdigest(),"cases":cases,"counts":{s:sum(c["status"]==s for c in cases) for s in ("passed","failed","error","skipped")},
            "scope":"Imported third-party report; no proof of APK identity, execution or coverage."}

def import_junit(store,path):
    path=Path(path)
    if path.stat().st_size>8*1024*1024:raise ValueError("JUnit XML exceeds import budget")
    result=parse_junit(path.read_bytes())
    # Persistent local inventory, not a device run or automatically trusted release gate.
    dest=store.root/"external-reports";dest.mkdir(mode=0o700,exist_ok=True)
    output=dest/(result["sha256"]+".json")
    if not output.exists():
        with output.open("x",encoding="utf-8") as stream:json.dump(result,stream,indent=2)
    return result

def capture_perfetto(store,bridge,serial,package,authorized):
    serial_name(serial);package_name(package)
    if not authorized or not serial.startswith("emulator-"):
        raise ValueError("Trace requires an authorized dedicated emulator")
    with device_lock(serial):
        run=store.start(serial,package,{"kind":"manual_perfetto","duration_seconds":5})
        remote="/data/misc/perfetto-traces/aegis-"+uuid.uuid4().hex+".perfetto-trace"
        state,reason="inconclusive","Trace not captured"
        try:
            bridge.ready(serial)
            store.append(run,"device",bridge.identity(serial))
            if bridge.foreground(serial)!=package:raise BridgeError("Target must be foreground before trace")
            store.append(run,"action",{"type":"perfetto_capture","duration_seconds":5,"categories":["sched","freq","gfx","view"]})
            bridge.device(serial,["shell","perfetto","-o",remote,"-t","5s","-b","8mb","sched","freq","gfx","view"],timeout=30)
            with tempfile.TemporaryDirectory(prefix="aegis-trace-") as directory:
                path=Path(directory)/"trace.perfetto-trace"
                bridge.device(serial,["pull",remote,str(path)],timeout=30)
                if not path.is_file() or not 0<path.stat().st_size<=32*1024*1024:raise ValueError("Trace absent or exceeds 32 MiB")
                data=path.read_bytes()
                store.append(run,"measurement",{"kind":"perfetto_trace","status":"captured","bytes":len(data),"raw":store.put(data),
                    "scope":"Five-second system trace while operator may interact; may include other process names. Not a controlled benchmark."})
            state,reason="observed","Raw Perfetto trace captured"
        except Exception as exc:reason=str(exc)[:1000]
        finally:
            try:bridge.device(serial,["shell","rm","-f",remote])
            except Exception:pass
        store.finish(run,state,reason)
        return run

def export_trace(store,run,path):
    report=store.report(run)
    if not report["evidence_integrity"] or report.get("ledger_integrity")=="mismatch":raise ValueError("Evidence integrity failed")
    event=next((e["payload"] for e in report["events"] if e["kind"]=="measurement" and e["payload"].get("kind")=="perfetto_trace"),None)
    if not event:raise ValueError("Selected run has no Perfetto trace")
    with Path(path).open("xb") as stream:stream.write(store.get(event["raw"]))
    return str(path)
