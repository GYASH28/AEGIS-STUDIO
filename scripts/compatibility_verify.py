"""API compatibility smoke: actual install and multi-step functional contract."""
import json
from pathlib import Path
from aegis.adb import Bridge
from aegis.engine import RunSpec,execute
from aegis.flows import load_flow
from aegis.store import Store

bridge=Bridge()
serial=next(d.serial for d in bridge.devices() if d.state=="device" and d.serial.startswith("emulator-"))
store=Store("build/compatibility-evidence")
flow=load_flow("fixtures/android/increment-flow.json")
run=execute(RunSpec(serial,"com.aegis.fixture","build/fixture/fixture.apk",2,42,True,None,True,flow=flow),store,bridge)
r=store.report(run)
Path("build/compatibility-evidence/result.json").write_text(json.dumps(r,indent=2))
assert r["run"]["state"]=="observed",r
assert r["evidence_integrity"] and r["ledger_integrity"]=="verified"
assert [e["payload"]["outcome"] for e in r["events"] if e["kind"]=="verdict"]==["pass","pass","pass"]
