"""Bounded, evidence-first smoke and exploration campaigns."""
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import random
import re
import time
import threading
from .adb import BridgeError, package_name, serial_name, inspect_apk, parse_nodes, actions_for

@dataclass(frozen=True)
class RunSpec:
    serial: str
    package: str
    apk: str | None = None
    steps: int = 0
    seed: int = 42
    authorized: bool = False

    def validate(self):
        serial_name(self.serial)
        package_name(self.package)
        if type(self.steps) is not int or not 0 <= self.steps <= 25:
            raise ValueError("Action budget must be between 0 and 25")
        if not self.authorized:
            raise ValueError("Explicit authorization for a dedicated test device is required")
        if self.steps and not self.serial.startswith("emulator-"):
            raise ValueError("Automated taps are limited to dedicated emulators in this release")

def fingerprint(nodes, package):
    # Text is omitted to reduce churn caused by dynamic values; state count is approximate.
    signature = [(n.get("class",""),n.get("resource-id",""),n.get("bounds",""),
                  n.get("checked",""),n.get("selected","")) for n in nodes if n.get("package")==package]
    return hashlib.sha256(json.dumps(signature).encode()).hexdigest()[:16]

def execute(spec, store, bridge, cancel=None, notify=lambda _:None, inspector=inspect_apk):
    spec.validate()
    cancel = cancel or threading.Event()
    metadata = asdict(spec)
    metadata.pop("authorized")
    if spec.apk:
        path = Path(spec.apk).resolve()
        if inspector(path) != spec.package:
            raise ValueError("APK identity does not match the requested package")
        with path.open("rb") as f:
            metadata["apk_sha256"] = hashlib.file_digest(f,"sha256").hexdigest()
        metadata["apk"] = path.name
    run = store.start(spec.serial,spec.package,metadata)
    def event(kind, payload):
        store.append(run,kind,payload)
        notify({"run":run,"kind":kind,"payload":payload})
    def check():
        if cancel.is_set():
            raise InterruptedError("Cancelled by operator")
    try:
        check()
        bridge.ready(spec.serial)
        event("device",bridge.identity(spec.serial))
        # Device clock avoids stale crash logs from before this run.
        since = bridge.device(spec.serial,["shell","date","+%m-%d\\ %H:%M:%S.000"]).strip()
        if not re.fullmatch(r"\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.000",since):
            raise BridgeError("Device clock not available")
        check()
        if spec.apk:
            event("action",{"type":"fresh_install"})
            if inspector(Path(spec.apk)) != spec.package:
                raise BridgeError("APK changed before installation")
            with Path(spec.apk).open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest() != metadata["apk_sha256"]:
                    raise BridgeError("APK content changed before installation")
            bridge.install(spec.serial,spec.apk,spec.package)
        elif not bridge.installed(spec.serial,spec.package):
            raise BridgeError("Package is not installed")
        check()
        event("action",{"type":"launch"})
        bridge.launch(spec.serial,spec.package)
        rng = random.Random(spec.seed)
        visited = set()
        for i in range(spec.steps+1):
            check()
            if cancel.wait(0.8):
                check()
            if bridge.foreground(spec.serial)!=spec.package:
                raise BridgeError("Target not confirmed in foreground; exploration stopped")
            shot = bridge.screenshot(spec.serial)
            hierarchy = bridge.hierarchy(spec.serial)
            nodes = parse_nodes(hierarchy)
            if not any(n.get("package")==spec.package for n in nodes):
                raise BridgeError("Target UI not observable")
            state = fingerprint(nodes,spec.package)
            event("observation",{"step":i,"state":state,"screenshot":store.put(shot),
                                 "hierarchy":store.put(hierarchy),"nodes":len(nodes)})
            if i==spec.steps:
                break
            candidates = [a for a in actions_for(nodes,spec.package) if (state,a) not in visited]
            if not candidates:
                event("coverage_limit",{"reason":"No untried eligible visible action"})
                break
            check()
            if bridge.foreground(spec.serial)!=spec.package:
                raise BridgeError("Foreground changed before tap")
            # Re-read hierarchy to avoid tapping stale coordinates.
            fresh = parse_nodes(bridge.hierarchy(spec.serial))
            candidates = [a for a in candidates if a in actions_for(fresh,spec.package)]
            if not candidates:
                event("coverage_limit",{"reason":"UI changed before action"})
                break
            chosen = rng.choice(candidates)
            visited.add((state,chosen))
            event("action",{"type":"tap","x":chosen[0],"y":chosen[1],"resource":chosen[2],
                            "label":chosen[3] or chosen[4]})
            bridge.tap(spec.serial,*chosen[:2])
        check()
        logs = bridge.crash_buffer(spec.serial,since)
        # Require process identity and a fatal exception in the same crash entry.
        crash = any(re.search(r"Process:\s*"+re.escape(spec.package)+r"(?:\:[\w.]+)?,\s*PID:", block)
                    for block in re.split(r"FATAL EXCEPTION",logs)[1:])
        event("diagnostic",{"kind":"crash_buffer","target_fatal_exception":crash,
                            "scope":"Best effort; ANRs and native crashes not certified"})
        if crash:
            event("finding",{"severity":"critical","type":"target_java_crash","detail":"Target fatal exception observed"})
            state,reason="failed","Target crash observed"
        else:
            state,reason="observed","Bounded observations complete; no semantic correctness claim"
    except InterruptedError as exc:
        state,reason="cancelled",str(exc)
    except Exception as exc:
        state,reason="inconclusive",str(exc)[:1000]
        # A lost foreground may be a crash; preserve uncertainty rather than pass.
    store.finish(run,state,reason)
    notify({"run":run,"kind":"finished","payload":{"state":state,"reason":reason}})
    return run
