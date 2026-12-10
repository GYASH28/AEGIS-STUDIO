import json
import tempfile
import unittest
from pathlib import Path
from aegis.ownership import device_lock,DeviceBusy
from aegis.store import Store
from aegis.bundle import export_bundle

class Reliability(unittest.TestCase):
    def test_host_lock(self):
        with tempfile.TemporaryDirectory() as d:
            with device_lock("emulator-5554",d):
                with self.assertRaises(DeviceBusy):
                    with device_lock("emulator-5554",d):pass
            with device_lock("emulator-5554",d):pass
    def test_chain(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(d);r=s.start("emulator-5554","com.test.app",{})
            s.append(r,"action",{"type":"launch"});s.finish(r,"observed","done")
            self.assertEqual(s.report(r)["ledger_integrity"],"verified")
            with s.db() as c:
                c.execute("UPDATE events SET payload=? WHERE run_id=? AND seq=2",(json.dumps({"type":"altered"}),r))
            self.assertEqual(s.report(r)["ledger_integrity"],"mismatch")
            with self.assertRaises(ValueError):export_bundle(s,r,Path(d)/"bad.zip")
    def test_atomic_terminal(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(d);r=s.start("emulator-5554","com.test.app",{})
            s.finish(r,"interrupted","fault simulation")
            self.assertEqual(s.report(r)["events"][-1]["payload"]["state"],"interrupted")
            with self.assertRaises(RuntimeError):s.append(r,"action",{})
