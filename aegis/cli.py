import argparse
from dataclasses import asdict
import json
from pathlib import Path
from .adb import Bridge, inspect_apk, doctor
from .engine import RunSpec, execute
from .store import Store
from .bundle import export_bundle, verify_bundle
from .replay import replay
from .matrix import campaign
from .security import audit
from .benchmark import evaluate
from .ownership import device_lock
from .repair import verify_candidate,check_patch
from .flows import load_flow
from .external import capture_perfetto,export_trace,import_junit
from .snapshots import snapshot_campaign, acknowledge_reset
from .baselines import Baselines
from .release import evaluate as evaluate_release, export_assessment

def main(argv=None):
    parser = argparse.ArgumentParser(prog="aegis")
    parser.add_argument("--data",default=str(Path.home()/".aegis"))
    commands = parser.add_subparsers(dest="command",required=True)
    commands.add_parser("devices")
    commands.add_parser("doctor")
    commands.add_parser("runs")
    commands.add_parser("baselines")
    p=commands.add_parser("approve-baseline")
    p.add_argument("name");p.add_argument("run");p.add_argument("--step",type=int,required=True);p.add_argument("--threshold",type=float,default=0)
    p.add_argument("--approve",action="store_true",required=True)
    p=commands.add_parser("compare-baseline")
    p.add_argument("name");p.add_argument("revision",type=int);p.add_argument("run");p.add_argument("--step",type=int,required=True)
    p = commands.add_parser("import-junit")
    p.add_argument("report_file")
    p = commands.add_parser("trace")
    p.add_argument("--serial",required=True)
    p.add_argument("--package",required=True)
    p.add_argument("--authorized-test-device",action="store_true",required=True)
    p = commands.add_parser("export-trace")
    p.add_argument("run")
    p.add_argument("destination")
    p = commands.add_parser("audit-apk")
    p.add_argument("apk")
    p = commands.add_parser("benchmark")
    p.add_argument("cases")
    p = commands.add_parser("inspect")
    p.add_argument("apk")
    p = commands.add_parser("run")
    p.add_argument("--serial",required=True)
    p.add_argument("--package",required=True)
    p.add_argument("--apk")
    p.add_argument("--steps",type=int,default=0)
    p.add_argument("--flow",help="Authored JSON flow; overrides action count")
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--expected-text",help="Exact target text required in final requested observation")
    p.add_argument("--diagnostics",action="store_true",help="Collect HWUI frame history, memory and accessibility screening")
    p.add_argument("--scenario",choices=["baseline","background_resume","process_restart"],default="baseline")
    p.add_argument("--strategy",choices=["novelty","seeded","local_model"],default="novelty")
    p.add_argument("--local-model",help="Installed local Ollama model; sends sanitized control IDs to loopback only")
    p.add_argument("--authorized-test-device",action="store_true",required=True)
    p = commands.add_parser("recover-checkpoint")
    p.add_argument("--serial",required=True)
    p.add_argument("--confirm-manual-reset",action="store_true",required=True)
    p = commands.add_parser("snapshot-campaign")
    p.add_argument("--serial",required=True)
    p.add_argument("--apk",required=True)
    p.add_argument("--branches",required=True)
    p.add_argument("--authorize-destructive-avd-restore",action="store_true",required=True)
    p = commands.add_parser("matrix")
    p.add_argument("--apk",required=True)
    p.add_argument("--branches",required=True,help="JSON branch file with independent emulator serials")
    p.add_argument("--authorized-test-device",action="store_true",required=True)
    p = commands.add_parser("verify-repair")
    p.add_argument("source")
    p.add_argument("--serial",required=True)
    p.add_argument("--apk",required=True)
    p.add_argument("--authorized-test-device",action="store_true",required=True)
    p = commands.add_parser("check-patch")
    p.add_argument("repository")
    p.add_argument("patch")
    p = commands.add_parser("replay")
    p.add_argument("source")
    p.add_argument("--serial",required=True)
    p.add_argument("--apk",required=True)
    p.add_argument("--authorized-test-device",action="store_true",required=True)
    p = commands.add_parser("release", help="Evaluate the candidate against the local release policy")
    p.add_argument("run")
    p.add_argument("--export", help="Write the assessment to a new JSON file")
    p = commands.add_parser("report")
    p.add_argument("run")
    p = commands.add_parser("verify-bundle")
    p.add_argument("archive")
    p = commands.add_parser("bundle")
    p.add_argument("run")
    p.add_argument("destination")
    p = commands.add_parser("recover")
    p.add_argument("run")
    p.add_argument("--confirm-worker-stopped",action="store_true",required=True)
    args = parser.parse_args(argv)
    try:
        store = Store(args.data)
        if args.command=="devices":
            result=[asdict(d) for d in Bridge().devices()]
        elif args.command=="doctor":
            result=doctor()
        elif args.command=="baselines":
            result=Baselines(store).list()
        elif args.command=="approve-baseline":
            result=Baselines(store).approve(args.name,args.run,args.step,args.threshold,args.approve)
        elif args.command=="compare-baseline":
            result=Baselines(store).compare(args.name,args.revision,args.run,args.step)
        elif args.command=="import-junit":
            result=import_junit(store,args.report_file)
        elif args.command=="trace":
            run=capture_perfetto(store,Bridge(),args.serial,args.package,args.authorized_test_device)
            result=store.report(run)
        elif args.command=="export-trace":
            result={"trace":export_trace(store,args.run,args.destination)}
        elif args.command=="audit-apk":
            result=audit(args.apk)
        elif args.command=="benchmark":
            file=Path(args.cases)
            if file.stat().st_size>1024*1024:raise ValueError("Benchmark manifest too large")
            result=evaluate(json.loads(file.read_text()))
        elif args.command=="inspect":
            result={"package":inspect_apk(args.apk)}
        elif args.command == "release":
            result = evaluate_release(store, args.run)
            if args.export:
                export_assessment(result, args.export)
        elif args.command=="runs":
            result=store.runs()
        elif args.command=="run":
            flow=load_flow(args.flow) if args.flow else None
            steps=len(flow["steps"]) if flow else args.steps
            run=execute(RunSpec(args.serial,args.package,args.apk,steps,args.seed,
                                args.authorized_test_device,args.expected_text,args.diagnostics,args.scenario,args.strategy,args.local_model,flow),store,Bridge())
            result=store.report(run)
        elif args.command=="recover-checkpoint":
            result=acknowledge_reset(store,Bridge(),args.serial,args.confirm_manual_reset)
        elif args.command=="snapshot-campaign":
            branchfile=Path(args.branches)
            if branchfile.stat().st_size>65536:raise ValueError("Branch manifest too large")
            result=snapshot_campaign(store,Bridge(),args.serial,args.apk,json.loads(branchfile.read_text()),args.authorize_destructive_avd_restore)
        elif args.command=="matrix":
            branchfile=Path(args.branches)
            if branchfile.stat().st_size>65536:raise ValueError("Branch manifest too large")
            result=campaign(store,Bridge(),args.apk,json.loads(branchfile.read_text()),args.authorized_test_device)
        elif args.command=="verify-repair":
            result=verify_candidate(store,Bridge(),args.source,args.serial,args.apk,args.authorized_test_device)
        elif args.command=="check-patch":
            result=check_patch(args.repository,args.patch)
        elif args.command=="replay":
            run=replay(store,Bridge(),args.source,args.serial,args.apk,args.authorized_test_device)
            result=store.report(run)
        elif args.command=="verify-bundle":
            result=verify_bundle(args.archive)
        elif args.command=="bundle":
            result={"bundle":str(export_bundle(store,args.run,args.destination))}
        elif args.command=="recover":
            serial=store.report(args.run)["run"]["serial"]
            with device_lock(serial,allow_recovery=True):
                store.finish(args.run,"interrupted","Operator confirmed worker stopped; reset test device before reuse")
            result=store.report(args.run)
        else:
            result=store.report(args.run)
        print(json.dumps(result,indent=2))
        if args.command in ("run","replay","trace") and result["run"]["state"]!="observed":
            return 2
        if args.command == "release" and result["decision"] != "policy_satisfied":
            return 2
        if args.command=="compare-baseline" and result["outcome"]!="within_threshold":return 2
        if args.command=="verify-repair" and result["outcome"]!="verified_for_contract":return 2
        if args.command=="check-patch" and result["status"]!="applicable":return 2
        if args.command=="snapshot-campaign" and (result["state"]!="completed" or any(b["status"]!="observed" or b.get("verdicts")!=["pass"] for b in result["branches"])):return 2
        if args.command=="matrix" and any(b["status"]!="observed" for b in result["branches"]):return 2
        return 0
    except Exception as exc:
        print(json.dumps({"error":str(exc)}))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
