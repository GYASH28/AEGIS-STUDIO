from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from aegis.adb import Device
from aegis.ownership import DeviceBusy, device_lock
from aegis.snapshots import RestoreTimeout, acknowledge_reset, ready_after_restore, snapshot_campaign
from aegis.store import Store


BRANCHES = [
    {"name": "a", "scenario": "baseline", "expected_text": "a"},
    {"name": "b", "scenario": "process_restart", "expected_text": "b"},
]
SERIAL = "emulator-5554"
PACKAGE = "com.test.app"
IDENTITY = {"api": "35", "fingerprint": "test"}
CHECKPOINT = "aegis_" + "a" * 32


class FakeBridge:
    def __init__(self, fail_at=None):
        self.ops = []
        self.fail_at = fail_at
        self.present = False
        self.marker = False
        self.status = "device"
        self.avd = "owned-fixture"

    def ready(self, serial, **options):
        pass

    def devices(self, **options):
        return [Device(SERIAL, self.status, "")]

    def reconnect_emulator(self, serial, **options):
        assert serial == SERIAL
        self.ops.append("reconnect")
        self.status = "device"

    def identity(self, serial, **options):
        return IDENTITY

    def avd_name(self, serial, **options):
        return self.avd

    def installed(self, serial, package, **options):
        return self.present

    def checkpoint_marker(self, serial, checkpoint, *, create=False, **options):
        if create:
            self.marker = True
        return self.marker

    def device(self, serial, args, timeout):
        verb = args[-2]
        self.ops.append(verb)
        if len(self.ops) == self.fail_at:
            return "KO: failed"
        if verb == "load":
            self.present = self.marker = False
        return "OK\n"


class Snapshots(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = Store(self.root / "first")
        self.apk = self.root / "fixture.apk"
        self.apk.write_bytes(b"owned fixture test double")
        self.locks = self.root / "locks"

    def run_campaign(self, bridge, cancel=None):
        def runner(spec, store, bridge, *args, **kwargs):
            self.assertFalse(bridge.present)
            self.assertFalse(bridge.marker)
            bridge.present = True
            rid = store.start(spec.serial, spec.package, {})
            store.append(rid, "verdict", {"outcome": "pass"})
            store.finish(rid, "observed", "ok")
            return rid

        return snapshot_campaign(self.store, bridge, SERIAL, self.apk, BRANCHES, True, cancel,
                                 inspector=lambda _: PACKAGE, runner=runner, lock_root=self.locks)

    def test_branch_and_final_restore(self):
        bridge = FakeBridge()
        result = self.run_campaign(bridge)
        self.assertEqual(result["state"], "completed")
        self.assertEqual([row["stage"] for row in result["restores"]], ["restoring", "restoring", "final_restore"])
        self.assertEqual(bridge.ops, ["save", "load", "load", "load", "delete"])
        self.assertFalse(bridge.present)
        self.assertFalse(bridge.marker)

    def test_cancelled_campaign_still_restores(self):
        bridge = FakeBridge()
        cancel = Event()
        cancel.set()
        result = self.run_campaign(bridge, cancel)
        self.assertTrue(result["cancelled"])
        self.assertEqual([row["status"] for row in result["branches"]], ["not_run", "not_run"])
        self.assertEqual(bridge.ops, ["save", "load", "delete"])

    def test_save_branch_restore_final_restore_and_delete_fail_closed(self):
        cases = [
            (1, "saving", ["not_run", "not_run"]),
            (2, "restoring", ["not_run", "not_run"]),
            (4, "final_restore", ["observed", "observed"]),
            (5, "deleting_checkpoint", ["observed", "observed"]),
        ]
        for failure, stage, statuses in cases:
            with self.subTest(stage=stage):
                bridge = FakeBridge(failure)
                result = self.run_campaign(bridge)
                self.assertEqual(result["state"], "recovery_required")
                self.assertEqual(result["failed_stage"], stage)
                self.assertTrue(result["checkpoint_may_exist"])
                self.assertEqual(len(bridge.ops), failure)
                self.assertEqual([row["status"] for row in result["branches"]], statuses)
                with self.assertRaises(DeviceBusy), device_lock(SERIAL, self.locks):
                    self.fail("quarantined device was released")
                with self.assertRaisesRegex(ValueError, "original workspace"):
                    acknowledge_reset(Store(self.root / "other"), bridge, SERIAL, True, self.locks)
                with self.assertRaisesRegex(ValueError, "Explicit confirmation"):
                    acknowledge_reset(self.store, bridge, SERIAL, False, self.locks)
                if bridge.marker:
                    bridge.present = False
                    with self.assertRaisesRegex(ValueError, "marker remains"):
                        acknowledge_reset(self.store, bridge, SERIAL, True, self.locks)
                bridge.present = bridge.marker = False
                recovered = acknowledge_reset(self.store, bridge, SERIAL, True, self.locks)
                self.assertEqual(recovered["state"], "recovered")

    def test_worker_death_keeps_quarantine_across_workspaces(self):
        child = """
import os
from pathlib import Path
import runpy
import sys

test = runpy.run_path(sys.argv[1])
case = test["Snapshots"]()
case.root = Path(sys.argv[2])
case.store = test["Store"](case.root / "first")
case.apk = case.root / "fixture.apk"
case.locks = case.root / "locks"
bridge = test["FakeBridge"]()
invoke = bridge.device

def die_during_load(serial, args, timeout):
    if args[-2] == "load":
        os._exit(23)
    return invoke(serial, args, timeout)

bridge.device = die_during_load
case.run_campaign(bridge)
"""
        result = subprocess.run([sys.executable, "-c", child, str(Path(__file__).resolve()), str(self.root)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 23, result.stderr)
        bridge = FakeBridge()
        with self.assertRaises(DeviceBusy), device_lock(SERIAL, self.locks):
            self.fail("process death bypassed recovery")
        with self.assertRaisesRegex(ValueError, "original workspace"):
            acknowledge_reset(Store(self.root / "other"), bridge, SERIAL, True, self.locks)
        bridge.avd = "different-fixture"
        with self.assertRaisesRegex(ValueError, "original disposable AVD"):
            acknowledge_reset(self.store, bridge, SERIAL, True, self.locks)
        bridge.avd = "owned-fixture"
        self.assertEqual(acknowledge_reset(self.store, bridge, SERIAL, True, self.locks)["state"], "recovered")
        with device_lock(SERIAL, self.locks):
            pass

    def test_reconnect_only_the_offline_target_once(self):
        bridge = FakeBridge()
        bridge.status = "offline"
        clock = 0

        def sleep(seconds):
            nonlocal clock
            clock += seconds

        with patch("aegis.snapshots.time.monotonic", lambda: clock), patch("aegis.snapshots.time.sleep", sleep):
            result = ready_after_restore(bridge, SERIAL, bridge.avd, IDENTITY, PACKAGE, CHECKPOINT)
        self.assertTrue(result["reconnect_requested"])
        self.assertEqual(bridge.ops, ["reconnect"])

    def test_restore_fails_on_persistent_marker_or_missing_transport(self):
        bridge = FakeBridge()
        bridge.marker = True
        with self.assertRaisesRegex(ValueError, "did not roll back"):
            ready_after_restore(bridge, SERIAL, bridge.avd, IDENTITY, PACKAGE, CHECKPOINT)
        bridge.devices = lambda **kwargs: []
        with self.assertRaisesRegex(RestoreTimeout, "ADB transport is missing"):
            ready_after_restore(bridge, SERIAL, bridge.avd, IDENTITY, PACKAGE, CHECKPOINT, timeout=0.01)
        self.assertEqual(bridge.ops, [])
