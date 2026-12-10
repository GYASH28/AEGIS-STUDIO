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

# The fixture is disposable. Each branch begins with a fresh installation.
branches=[]
for scenario,expected in [("background_resume","AEGIS fixture: 1"),("process_restart","AEGIS fixture: 0")]:
    bridge.device(serial,["uninstall",pkg],timeout=60)
    rid=execute(RunSpec(serial,pkg,apk,1,42,True,expected,True,scenario),store,bridge)
    branch=store.report(rid);branches.append(branch)
    assert branch["run"]["state"]=="observed",branch
    assert any(e["kind"]=="action" and e["payload"].get("scenario")==scenario for e in branch["events"])
    assert any(e["kind"]=="verdict" and e["payload"]["outcome"]=="pass" for e in branch["events"])
Path("build/android-evidence/lifecycle-branches.json").write_text(json.dumps(branches,indent=2))

# Known seeded defects: clean control, incorrect increment and target crash.
from aegis.security import audit
from aegis.benchmark import evaluate
security=audit(apk)
Path("build/android-evidence/apk-security.json").write_text(json.dumps(security,indent=2))
assert security["signature"]["status"]=="verified",security
cases=[{"id":"clean","defective":False,"outcome":"not_detected","run":run}]
for variant,kind in [("logic","explicit_contract_failure"),("crash","target_java_crash")]:
    bridge.device(serial,["uninstall",pkg],timeout=60)
    variant_apk=f"build/fixture-{variant}/fixture.apk"
    rid=execute(RunSpec(serial,pkg,variant_apk,1,42,True,"AEGIS fixture: 1",True),store,bridge)
    result=store.report(rid)
    detected=any(e["kind"]=="finding" and e["payload"]["type"]==kind for e in result["events"])
    cases.append({"id":variant,"defective":True,"outcome":"detected" if detected else "unknown" if result["run"]["state"]=="inconclusive" else "not_detected","run":rid})
metrics=evaluate(cases)
Path("build/android-evidence/seeded-benchmark.json").write_text(json.dumps({"cases":cases,"metrics":metrics},indent=2))
assert metrics["tp"]==2 and metrics["fp"]==0 and metrics["unknown"]==0,metrics

# Independently verify the corrected binary against the wrong-increment trace.
from aegis.repair import verify_candidate
logic=next(c["run"] for c in cases if c["id"]=="logic")
bridge.device(serial,["uninstall",pkg],timeout=60)
repaired=verify_candidate(store,bridge,logic,serial,apk,True)
Path("build/android-evidence/repair-verification.json").write_text(json.dumps(repaired,indent=2))
assert repaired["outcome"]=="verified_for_contract",repaired

# Authored multi-step flow: assert both intermediate and final states.
from aegis.flows import load_flow
bridge.device(serial,["uninstall",pkg],timeout=60)
flow=load_flow("fixtures/android/increment-flow.json")
flow_run=execute(RunSpec(serial,pkg,apk,2,42,True,None,True,flow=flow),store,bridge)
flow_result=store.report(flow_run)
Path("build/android-evidence/authored-flow.json").write_text(json.dumps(flow_result,indent=2))
assert flow_result["run"]["state"]=="observed",flow_result
assert [e["payload"]["outcome"] for e in flow_result["events"] if e["kind"]=="verdict"]==["pass","pass","pass"]

# Raw trace from the actual foreground fixture, using the Android Perfetto service.
from aegis.external import capture_perfetto,export_trace
trace_run=capture_perfetto(store,bridge,serial,pkg,True)
trace_report=store.report(trace_run)
Path("build/android-evidence/perfetto-report.json").write_text(json.dumps(trace_report,indent=2))
assert trace_report["run"]["state"]=="observed",trace_report
export_trace(store,trace_run,"build/android-evidence/fixture.perfetto-trace")
