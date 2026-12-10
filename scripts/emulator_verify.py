"""Real-device lane: no mocks. Run only on a disposable dedicated emulator."""
import json
import os
from pathlib import Path
from aegis.adb import Bridge, inspect_apk
from aegis.engine import RunSpec, execute
from aegis.store import Store

bridge=Bridge()
serial=os.environ.get("ANDROID_SERIAL") or next(d.serial for d in bridge.devices() if d.state=="device" and d.serial.startswith("emulator-"))
if not serial.startswith("emulator-"):
    raise RuntimeError("CI requires a disposable emulator")
store=Store("build/android-evidence")
apk="build/fixture/fixture.apk"
pkg=inspect_apk(apk)
assert pkg=="com.aegis.fixture",pkg
run=execute(RunSpec(serial,pkg,apk,1,42,True,"AEGIS fixture: 1",True),store,bridge)
report=store.report(run)
Path("build/android-evidence/report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
assert report["run"]["state"]=="observed",report
assert report["evidence_integrity"]
observed=[e for e in report["events"] if e["kind"]=="observation"]
assert len(observed)==2,observed
from aegis.adb import parse_nodes
texts=[n.get("text") for n in parse_nodes(store.get(observed[-1]["payload"]["hierarchy"]))]
assert "AEGIS fixture: 1" in texts,texts
assert report["release_gate"]=="not_certified"
assert any(e["kind"]=="verdict" and e["payload"]["outcome"]=="pass" for e in report["events"])

assert {e["payload"]["kind"] for e in report["events"] if e["kind"]=="measurement"}=={"frame_stats","memory"}
assert any(e["kind"]=="heuristic" for e in report["events"])

# Dedicated CI fixture only: explicitly uninstall to prove a fresh replay.
from aegis.replay import replay
bridge.device(serial,["uninstall",pkg],timeout=60)
replayed=replay(store,bridge,run,serial,apk,True)
r=store.report(replayed)
Path("build/android-evidence/replay.json").write_text(json.dumps(r,indent=2))
assert r["run"]["state"]=="observed",r
assert any(e["kind"]=="replay_match" for e in r["events"])
assert any(e["kind"]=="verdict" and e["payload"]["outcome"]=="pass" for e in r["events"])
