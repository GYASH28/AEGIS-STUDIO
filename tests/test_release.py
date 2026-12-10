import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aegis.cli import main
from aegis.oracle import VERSION
from aegis.release import evaluate, record_exception
from aegis.store import Store


class ReleasePolicyTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = Store(self.root)
        self.package = "com.aegis.fixture"
        self.serial = "emulator-5554"

    def run_with_assertion(self, *, outcome="pass", captured="Ready", observed_step=1):
        spec = {"package": self.package, "serial": self.serial,
                "apk_sha256": "2" * 64, "steps": 1, "expected_text": "Ready"}
        run = self.store.start(self.serial, self.package, spec)
        self.store.append(run, "device", {"api": "35"})
        hierarchy = self.store.put(f'<hierarchy><node package="{self.package}" text="{captured}"/></hierarchy>'.encode())
        screenshot = self.store.put(b"fixture screenshot")
        self.store.append(run, "observation", {"step": observed_step, "hierarchy": hierarchy, "screenshot": screenshot})
        self.store.append(run, "verdict", {"oracle": VERSION, "expected": "Ready", "step": 1,
                                            "outcome": outcome, "evidence": hierarchy})
        self.store.finish(run, "observed" if outcome == "pass" else "failed", "Test fixture completed")
        return run, hierarchy

    def states(self, run):
        result = evaluate(self.store, run)
        return {gate["id"]: gate["state"] for gate in result["gates"]}

    def test_verified_local_evidence_leaves_qualification_gates_held(self):
        run, _ = self.run_with_assertion()
        result = evaluate(self.store, run)
        self.assertEqual(result["decision"], "held")
        self.assertEqual(result["candidate"]["api"], "35")
        self.assertEqual(self.states(run), {"integrity": "verified", "failures": "verified", "contracts": "verified",
                                            "regression": "unverified", "performance": "unverified",
                                            "accessibility": "unverified", "security": "unverified"})

    def test_report_rechecks_the_observed_hierarchy_and_step(self):
        forged, _ = self.run_with_assertion(captured="Wrong")
        wrong_step, _ = self.run_with_assertion(observed_step=0)
        failed, _ = self.run_with_assertion(outcome="fail", captured="Wrong")
        self.assertEqual(self.states(forged)["contracts"], "unverified")
        self.assertEqual(self.states(wrong_step)["contracts"], "unverified")
        self.assertEqual(self.states(failed)["contracts"], "failed")
        self.assertEqual(self.states(failed)["failures"], "failed")

    def test_unbound_run_and_missing_blob_fail_candidate_integrity(self):
        run, hierarchy = self.run_with_assertion()
        (self.store.blobs / hierarchy).unlink()
        self.assertEqual(self.states(run)["integrity"], "failed")
        self.assertEqual(self.states(run)["contracts"], "unverified")
        other, _ = self.run_with_assertion()
        with self.store.db() as connection:
            connection.execute("UPDATE runs SET package=? WHERE id=?", ("com.aegis.changed", other))
        self.assertEqual(self.states(other)["integrity"], "failed")

    def test_exceptions_keep_original_gate_state_and_expire_for_exact_candidate(self):
        run, _ = self.run_with_assertion()
        other, _ = self.run_with_assertion()
        key = record_exception(self.store, run, "performance", "Operator", "Physical device booking pending", 155, now=100)
        active = evaluate(self.store, run, now=154)
        self.assertEqual(active["exceptions"][0]["id"], key)
        self.assertEqual(active["exceptions"][0]["status"], "active")
        self.assertEqual(active["decision"], "held")
        self.assertIn("performance", active["blockers"])
        self.assertEqual(evaluate(self.store, run, now=155)["exceptions"][0]["status"], "expired")
        self.assertEqual(evaluate(self.store, other, now=154)["exceptions"], [])
        with self.assertRaises(ValueError):
            record_exception(self.store, run, "integrity", "Operator", "Allow", 155, now=100)
        with self.assertRaises(ValueError):
            record_exception(self.store, run, "performance", "Operator", "Allow", 99, now=100)

    def test_cli_returns_hold_and_refuses_to_replace_existing_export(self):
        run, _ = self.run_with_assertion()
        destination = self.root / "assessment.json"
        args = ["--data", str(self.root), "release", run, "--export", str(destination)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(args), 2)
            self.assertEqual(main(args), 1)
        self.assertEqual(json.loads(destination.read_text())["decision"], "held")
