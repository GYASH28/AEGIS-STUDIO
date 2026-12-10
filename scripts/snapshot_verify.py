import json
from pathlib import Path
from aegis.adb import Bridge
from aegis.store import Store
from aegis.snapshots import snapshot_campaign
bridge=Bridge();serial=next(d.serial for d in bridge.devices() if d.state=="device" and d.serial.startswith("emulator-"))
store=Store("build/snapshot-evidence")
branches=json.loads(Path("fixtures/android/snapshot-branches.json").read_text())
r=snapshot_campaign(store,bridge,serial,"build/fixture/fixture.apk",branches,True)
Path("build/snapshot-evidence/result.json").write_text(json.dumps(r,indent=2))
assert r["state"]=="completed",r
assert all(b["status"]=="observed" and b["verdicts"]==["pass"] and b["evidence_integrity"] and b["ledger_integrity"]=="verified" for b in r["branches"]),r
assert not bridge.installed(serial,"com.aegis.fixture")
