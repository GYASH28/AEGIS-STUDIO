import tempfile
import unittest
from aegis.store import Store
from aegis.investigation import reproduction_plan

class Investigation(unittest.TestCase):
    def test_rule_history(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(d);rid=s.save_rule("Contrast","Check contrast with evidence")
            self.assertEqual(s.rules()[0]["status"],"draft")
            s.review_rule(rid)
            self.assertEqual(s.rules()[0]["revision"],2)
            self.assertEqual(s.rules()[0]["status"],"reviewed")
            with self.assertRaises(ValueError):s.review_rule(rid)
            with s.db() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM rules").fetchone()[0],2)
    def test_reproduction(self):
        report={"run":{"id":"run","package":"com.example.app","serial":"emulator-5554","state":"observed","spec":{"seed":42}},"events":[{"kind":"action","payload":{"type":"launch"}},{"kind":"diagnostic","payload":{}}]}
        plan=reproduction_plan(report)
        self.assertEqual(plan["actions"],[{"type":"launch"}])
        self.assertIn("Manual",plan["constraints"])
