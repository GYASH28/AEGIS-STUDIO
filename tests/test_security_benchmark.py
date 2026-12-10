import unittest
from aegis.security import manifest_checks
from aegis.benchmark import evaluate
class SecurityBenchmark(unittest.TestCase):
    def test_manifest(self):
        raw="E: manifest\n  E: application\n    A: android:debuggable(0x1)=(type 0x12)0xffffffff\n    A: android:allowBackup(0x2)=(type 0x12)0x0\n    E: activity\n      A: android:usesCleartextTraffic(0x3)=(type 0x12)0xffffffff\n"
        values={x["control"]:x["status"] for x in manifest_checks(raw)}
        self.assertEqual(values,{"debuggable":"review","allowBackup":"explicitly_disabled","usesCleartextTraffic":"unknown_or_default"})
    def test_unknown_denominator(self):
        r=evaluate([{"id":"a","defective":True,"outcome":"detected"},{"id":"b","defective":True,"outcome":"unknown"},{"id":"c","defective":False,"outcome":"not_detected"}])
        self.assertEqual(r["recall_all_known"],.5);self.assertEqual(r["unknown"],1);self.assertEqual(r["precision_adjudicated"],1)
        with self.assertRaises(ValueError):evaluate([{"id":"a","defective":True,"outcome":"bad"}])
