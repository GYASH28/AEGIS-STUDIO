"""Bounded, evidence-first smoke and exploration campaigns."""
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import random
import re
import time
import threading
import tempfile
import shutil
from .oracle import visible_text
from .planner import novelty,model_choice,MODEL
from .ownership import device_lock
from .flows import validate_flow,select_control
from .diagnostics import collect,parse_density,accessibility_hints
from .adb import BridgeError, package_name, serial_name, inspect_apk, parse_nodes, actions_for

@dataclass(frozen=True)
class RunSpec:
    serial: str
    package: str
    apk: str | None = None
    steps: int = 0
    seed: int = 42
    authorized: bool = False
    expected_text: str | None = None
    diagnostics: bool = False
    scenario: str = "baseline"
    strategy: str = "novelty"
    local_model: str | None = None
    flow: dict | None = None

    def validate(self):
        serial_name(self.serial)
        package_name(self.package)
        if type(self.steps) is not int or not 0 <= self.steps <= 25:
            raise ValueError("Action budget must be between 0 and 25")
        if self.expected_text is not None and (not isinstance(self.expected_text,str) or not self.expected_text.strip() or len(self.expected_text)>256):
            raise ValueError("Expected text must contain 1–256 characters")
        if not self.authorized:
            raise ValueError("Explicit authorization for a dedicated test device is required")
        if self.flow is not None:
            validate_flow(self.flow)
            if len(self.flow["steps"])!=self.steps or self.scenario!="baseline":raise ValueError("Flow requires matching steps and baseline scenario")
        if self.strategy not in ("seeded","novelty","local_model"):raise ValueError("Unknown exploration strategy")
        if self.strategy=="local_model" and (not self.local_model or not MODEL.fullmatch(self.local_model)):
            raise ValueError("Provide an installed local Ollama model name")
        if self.scenario not in ("baseline","background_resume","process_restart"):
            raise ValueError("Unknown lifecycle scenario")
        if self.scenario!="baseline" and self.steps<1:
            raise ValueError("Lifecycle scenarios require at least one tap")
        if (self.steps or self.scenario!="baseline") and not self.serial.startswith("emulator-"):
            raise ValueError("Automated taps are limited to dedicated emulators in this release")

def fingerprint(nodes, package):
    # Text is omitted to reduce churn caused by dynamic values; state count is approximate.
    signature = [(n.get("class",""),n.get("resource-id",""),n.get("bounds",""),
                  n.get("checked",""),n.get("selected","")) for n in nodes if n.get("package")==package]
    return hashlib.sha256(json.dumps(signature).encode()).hexdigest()[:16]

def record_crash(bridge,spec,store,event,since):
    logs=bridge.crash_buffer(spec.serial,since)
    matching=[block for block in re.split(r"FATAL EXCEPTION",logs)[1:]
              if re.search(r"Process:\s*"+re.escape(spec.package)+r"(?:\:[\w.]+)?,\s*PID:",block)]
    payload={"kind":"crash_buffer","target_fatal_exception":bool(matching),
             "scope":"Best effort; ANRs and native crashes not certified"}
    if matching:
        # Only a bounded excerpt beginning at the matching process line.
        lines=[]
        for block in matching[:10]:
            for line in block.splitlines()[:50]:
                if "AndroidRuntime" in line or line.startswith(("Process:","java.","Caused by:","\tat ")):
                    lines.append(line[:500])
        payload["raw"]=store.put("\n".join(lines).encode("utf-8"))
    event("diagnostic",payload)
    return bool(matching)

def execute(spec, store, bridge, cancel=None, notify=lambda _:None, inspector=inspect_apk, **options):
    spec.validate()
    with device_lock(spec.serial):
        return _execute(spec,store,bridge,cancel,notify,inspector,**options)

def _execute(spec, store, bridge, cancel=None, notify=lambda _:None, inspector=inspect_apk, *, replay_actions=None, source_run=None, expected_device=None, expected_apk_digest=None):
    spec.validate()
    cancel = cancel or threading.Event()
    metadata = asdict(spec)
    metadata.pop("authorized")
    if replay_actions is not None:
        if len(replay_actions)!=spec.steps or not spec.apk or not source_run:
            raise ValueError("Replay requires a matching APK and action budget")
        metadata["replay_source"]=source_run
    staged=None
    since=None
    crash_checked=False
    if spec.apk:
        path = Path(spec.apk).resolve()
        if inspector(path) != spec.package:
            raise ValueError("APK identity does not match the requested package")
        with path.open("rb") as f:
            metadata["apk_sha256"] = hashlib.file_digest(f,"sha256").hexdigest()
        metadata["apk"] = path.name
        if expected_apk_digest and metadata["apk_sha256"]!=expected_apk_digest:
            raise ValueError("APK no longer matches source run")
    run = store.start(spec.serial,spec.package,metadata)
    def event(kind, payload):
        store.append(run,kind,payload)
        notify({"run":run,"kind":kind,"payload":payload})
    def check():
        if cancel.is_set():
            raise InterruptedError("Cancelled by operator")
    def wait_for_launch():
        # Monkey confirms intent dispatch. Activity visibility can lag on a cold AVD.
        deadline = time.monotonic() + 6
        foreground = None
        while (remaining := deadline - time.monotonic()) > 0:
            check()
            foreground = bridge.foreground(spec.serial, timeout=min(2, remaining))
            if foreground == spec.package:
                return
            cancel.wait(min(.4, max(0, deadline - time.monotonic())))
        check()
        raise BridgeError(f"Target not confirmed in foreground after launch (observed {foreground or 'unknown'})")

    try:
        check()
        bridge.ready(spec.serial)
        identity=bridge.identity(spec.serial)
        event("device",identity)
        if expected_device and any(identity.get(k)!=expected_device.get(k) for k in ("api","fingerprint")):
            raise BridgeError("Replay device API or build fingerprint differs")
        # Device clock avoids stale crash logs from before this run.
        since = bridge.device(spec.serial,["shell","date","+%m-%d\\ %H:%M:%S.000"]).strip()
        if not re.fullmatch(r"\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.000",since):
            raise BridgeError("Device clock not available")
        check()
        if spec.apk:
            event("action",{"type":"fresh_install"})
            # Private staging prevents a path substitution between hashing and installation.
            staged=tempfile.TemporaryDirectory(prefix="aegis-apk-")
            copied=Path(staged.name)/"target.apk"
            with Path(spec.apk).open("rb") as src,copied.open("xb") as dst:
                remaining=512*1024*1024
                while chunk:=src.read(1024*1024):
                    check()
                    remaining-=len(chunk)
                    if remaining<0:raise BridgeError("APK staging budget exceeded")
                    dst.write(chunk)
            if inspector(copied)!=spec.package:
                raise BridgeError("Staged APK identity mismatch")
            with copied.open("rb") as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=metadata["apk_sha256"]:
                    raise BridgeError("Staged APK digest mismatch")
            bridge.install(spec.serial,copied,spec.package)
        elif not bridge.installed(spec.serial,spec.package):
            raise BridgeError("Package is not installed")
        check()
        event("action",{"type":"launch"})
        bridge.launch(spec.serial,spec.package)
        wait_for_launch()
        rng = random.Random(spec.seed)
        visited = set()
        model_calls=0
        last_observation = None
        flow_failed=False
        evidence_bytes=0
        deadline=time.monotonic()+1200
        density=None
        if spec.diagnostics:
            try:density=parse_density(bridge.device(spec.serial,["shell","wm","density"]))
            except Exception:pass
        for i in range(spec.steps+1):
            check()
            if time.monotonic()>deadline:raise BridgeError("Observation wall-time budget exceeded")
            if cancel.wait(0.8):
                check()
            if bridge.foreground(spec.serial)!=spec.package:
                raise BridgeError("Target not confirmed in foreground; exploration stopped")
            # Bracket the image with two hierarchy reads. This is a consistency
            # check, not atomic synchronization of the renderer and UI tree.
            for capture_attempt in range(3):
                check()
                before=bridge.hierarchy(spec.serial)
                nodes_before=parse_nodes(before)
                if not any(n.get("package")==spec.package for n in nodes_before):
                    if cancel.wait(.6):check()
                    continue
                shot=bridge.screenshot(spec.serial)
                hierarchy=bridge.hierarchy(spec.serial)
                nodes=parse_nodes(hierarchy)
                if nodes_before==nodes and bridge.foreground(spec.serial)==spec.package:
                    break
                if cancel.wait(.6):check()
            else:
                raise BridgeError("Target screenshot and hierarchy could not be consistency-checked")
            evidence_bytes+=len(shot)+len(hierarchy)
            if evidence_bytes>250*1024*1024 or len(shot)>32*1024*1024:raise BridgeError("Capture evidence budget exceeded")
            state = fingerprint(nodes,spec.package)
            last_observation={"step":i,"state":state,"screenshot":store.put(shot),
                              "hierarchy":store.put(hierarchy),"nodes":len(nodes),"capture_consistency":"matching_bracketing_hierarchies"}
            event("observation",last_observation)
            if spec.diagnostics:
                hints=accessibility_hints(hierarchy,spec.package,density)
                event("heuristic",{"kind":"accessibility","step":i,"evidence":last_observation["hierarchy"],"hints":hints,"density":density,"scope":"Screening only; not TalkBack or accessibility certification"})
            if spec.flow is not None:
                expected=spec.flow["initial_text"] if i==0 else spec.flow["steps"][i-1]["expect_text"]
                if expected is not None:
                    verdict=visible_text(nodes,spec.package,expected)
                    event("verdict",{**verdict,"evidence":last_observation["hierarchy"],"step":i,"contract":"authored_flow"})
                    if verdict["outcome"]!="pass":
                        flow_failed=True
                        event("finding",{"severity":"high","type":"explicit_contract_failure","detail":verdict["reason"],"evidence":last_observation["hierarchy"]})
                        break
            if i==spec.steps:
                break
            candidates = [a for a in actions_for(nodes,spec.package) if replay_actions is not None or spec.flow is not None or (state,a) not in visited]
            if not candidates:
                if replay_actions is not None or spec.flow is not None:raise BridgeError("Required action has no eligible target")
                event("coverage_limit",{"reason":"No untried eligible visible action"})
                break
            check()
            if bridge.foreground(spec.serial)!=spec.package:
                raise BridgeError("Foreground changed before tap")
            # Re-read hierarchy to avoid tapping stale coordinates.
            fresh = parse_nodes(bridge.hierarchy(spec.serial))
            candidates = [a for a in candidates if a in actions_for(fresh,spec.package)]
            if not candidates:
                if replay_actions is not None or spec.flow is not None:raise BridgeError("Required action diverged before execution")
                event("coverage_limit",{"reason":"UI changed before action"})
                break
            if replay_actions is not None:
                expected=replay_actions[i]
                if state!=expected.source_state or fingerprint(fresh,spec.package)!=state:
                    raise BridgeError("Replay source state diverged")
                matched=[a for a in candidates if a[:3]==(expected.x,expected.y,expected.resource) and (a[3] or a[4])==expected.label]
                if len(matched)!=1:raise BridgeError("Replay selector not uniquely matched")
                chosen=matched[0]
                event("replay_match",{"step":i,"source_state":state})
            elif spec.flow is not None:
                chosen=select_control(candidates,spec.flow["steps"][i]["selector"])
                event("planner",{"strategy":"authored_flow","status":"unique_selector_matched"})
            else:
                chosen=novelty(candidates,visited,rng) if spec.strategy!="seeded" else rng.choice(candidates)
                if spec.strategy=="local_model" and model_calls<4 and len(candidates)>1:
                    model_calls+=1
                    try:
                        chosen=model_choice(candidates,spec.local_model)
                        event("planner",{"strategy":"local_model","model":spec.local_model,"status":"eligible_index_selected"})
                    except Exception:
                        event("planner",{"strategy":"novelty","status":"local_model_unavailable_or_invalid"})
                else:
                    event("planner",{"strategy":"seeded" if spec.strategy=="seeded" else "novelty","status":"eligible_action_selected"})
            check()
            # Model inference can take time; revalidate a selected control immediately before use.
            if bridge.foreground(spec.serial)!=spec.package or chosen not in actions_for(parse_nodes(bridge.hierarchy(spec.serial)),spec.package):
                raise BridgeError("Selected control changed before execution")
            visited.add((state,chosen))
            event("action",{"type":"tap","x":chosen[0],"y":chosen[1],"resource":chosen[2],
                            "label":chosen[3] or chosen[4],"source_state":state})
            bridge.tap(spec.serial,*chosen[:2])
            if i==0 and spec.scenario!="baseline":
                check()
                if cancel.wait(.5):check()
                event("action",{"type":"lifecycle","scenario":spec.scenario,"after_step":i})
                bridge.lifecycle(spec.serial,spec.package,spec.scenario)
                wait_for_launch()
        check()
        if spec.diagnostics:collect(bridge,spec.serial,spec.package,store,event)
        crash = record_crash(bridge,spec,store,event,since)
        crash_checked=True
        assertion_failed=False
        if spec.expected_text is not None:
            # If the budget was not completed, the final-step contract was not exercised.
            if last_observation is None or last_observation["step"]!=spec.steps:
                event("verdict",{"oracle":"visible-text-exact/1","outcome":"not_run",
                                 "expected":spec.expected_text,"reason":"Requested final step not reached"})
            else:
                evidence=last_observation["hierarchy"]
                verdict=visible_text(parse_nodes(store.get(evidence)),spec.package,spec.expected_text)
                event("verdict",{**verdict,"evidence":evidence,"step":spec.steps})
                assertion_failed=verdict["outcome"]=="fail"
                if assertion_failed:
                    event("finding",{"severity":"high","type":"explicit_contract_failure",
                                     "detail":verdict["reason"],"evidence":evidence})
        if crash:
            event("finding",{"severity":"critical","type":"target_java_crash","detail":"Target fatal exception observed"})
            state,reason="failed","Target crash observed"
        elif assertion_failed or flow_failed:
            state,reason="failed","Explicit observation contract violated"
        elif spec.expected_text is not None and last_observation["step"]!=spec.steps:
            state,reason="inconclusive","Requested final step not reached"
        else:
            state,reason="observed","Bounded observations complete; not a release certification"
    except InterruptedError as exc:
        state,reason="cancelled",str(exc)
    except Exception as exc:
        state,reason="inconclusive",str(exc)[:1000]
        if since and not crash_checked:
            try:
                if record_crash(bridge,spec,store,event,since):
                    event("finding",{"severity":"critical","type":"target_java_crash","detail":"Target fatal exception observed after interruption"})
                    state,reason="failed","Target crash observed"
            except Exception:
                pass  # Unknown remains inconclusive.
    finally:
        if staged is not None:
            try:staged.cleanup()
            except OSError:
                state,reason="inconclusive","Private staging cleanup failed; inspect temporary files"
    store.finish(run,state,reason)
    notify({"run":run,"kind":"finished","payload":{"state":state,"reason":reason}})
    return run
