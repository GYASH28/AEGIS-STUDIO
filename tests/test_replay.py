import unittest
from aegis.replay import recorded_actions

class ReplayValidation(unittest.TestCase):
    def test_recorded(self):
        r={"evidence_integrity":True,"run":{"state":"observed"},"events":[
            {"kind":"action","payload":{"type":"launch"}},
            {"kind":"action","payload":{"type":"tap","source_state":"abc","resource":"id","label":"Go","x":50,"y":50}}]}
        self.assertEqual(recorded_actions(r)[0].resource,"id")
        r["evidence_integrity"]=False
        with self.assertRaises(ValueError):recorded_actions(r)
    def test_unknown_action(self):
        r={"evidence_integrity":True,"run":{"state":"observed"},"events":[{"kind":"action","payload":{"type":"unknown"}}]}
        with self.assertRaises(ValueError):recorded_actions(r)
