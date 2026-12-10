"""Verify repeated checkpoint cycles on a disposable emulator and keep every result."""

import argparse
import json
from pathlib import Path

from aegis.adb import Bridge
from aegis.snapshots import snapshot_campaign
from aegis.store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", help="Explicit disposable emulator serial")
    parser.add_argument("--output", type=Path, default=Path("build/snapshot-evidence"))
    parser.add_argument("--lock-root", type=Path, help="Lock directory for a separately isolated local ADB lab")
    parser.add_argument("--cycles", type=int, default=3, choices=range(1, 6))
    args = parser.parse_args()
    bridge = Bridge()
    serial = args.serial
    if serial is None:
        devices = [d.serial for d in bridge.devices() if d.state == "device" and d.serial.startswith("emulator-")]
        if len(devices) != 1:
            parser.error("Expected exactly one online disposable emulator; specify --serial")
        serial = devices[0]
    branches = json.loads(Path("fixtures/android/snapshot-branches.json").read_text(encoding="utf-8"))
    for cycle in range(1, args.cycles + 1):
        store = Store(args.output / f"cycle-{cycle}")
        result = snapshot_campaign(store, bridge, serial, "build/fixture/fixture.apk", branches, True,
                                   lock_root=args.lock_root)
        (store.root / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        if result["state"] != "completed":
            raise RuntimeError(f'Cycle {cycle} failed in {result.get("failed_stage")}: {result.get("reason")}')
        if len(result["restores"]) != len(branches) + 1 or result["restores"][-1]["stage"] != "final_restore":
            raise RuntimeError(f"Cycle {cycle} lacks a confirmed final restore")
        if not all(branch["status"] == "observed" and branch["verdicts"] == ["pass"]
                   and branch["evidence_integrity"] and branch["ledger_integrity"] == "verified"
                   for branch in result["branches"]):
            raise RuntimeError(f"Cycle {cycle} contains an unverified branch: {result['branches']}")
        if bridge.installed(serial, "com.aegis.fixture") or bridge.checkpoint_marker(serial, result["checkpoint"]):
            raise RuntimeError(f"Cycle {cycle} left guest test state behind")
        print(f"Cycle {cycle} verified: {len(branches)} branches and final rollback", flush=True)


if __name__ == "__main__":
    main()
