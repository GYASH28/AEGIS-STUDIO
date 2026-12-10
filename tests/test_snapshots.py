import tempfile
import unittest
from pathlib import Path
from aegis.snapshots import snapshot_campaign, acknowledge_reset
from aegis.ownership import device_lock,DeviceBusy
from aegis.store import Store

BRANCHES=[{"name":"a","scenario":"baseline","expected_text":"a"},{"name":"b","scenario":"process_restart","expected_text":"b"}]
class Fake:
    def __init__(self,fail=False):self.ops=[];self.fail=fail;self.present=False
    def ready(self,s):pass
    def identity(self,s):return {"api":"35","fingerprint":"test"}
    def installed(self,s,p):return self.present
    def device(self,s,args,timeout):
        verb=args[-2];self.ops.append(verb)
        if verb=="load":
            if self.fail:return "KO: failed"
            self.present=False
        return "OK\n"

class Snapshots(unittest.TestCase):
    def test_branch_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);apk=Path(d)/"a.apk";apk.write_bytes(b"fixture");bridge=Fake()
            def runner(spec,store,bridge,*args,**kw):
                self.assertFalse(bridge.present);bridge.present=True
                r=store.start(spec.serial,spec.package,{})
                store.append(r,"verdict",{"outcome":"pass"});store.finish(r,"observed","ok");return r
            result=snapshot_campaign(store,bridge,"emulator-5554",apk,BRANCHES,True,inspector=lambda _: "com.test.app",runner=runner,lock_root=Path(d)/"locks")
            self.assertEqual(result["state"],"completed")
            self.assertEqual(bridge.ops,["save","load","load","load","delete"])
            self.assertFalse(bridge.present)
    def test_failed_restore_stops(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);apk=Path(d)/"a.apk";apk.write_bytes(b"fixture");bridge=Fake(True)
            result=snapshot_campaign(store,bridge,"emulator-5554",apk,BRANCHES,True,inspector=lambda _: "com.test.app",runner=lambda *a,**k:self.fail("must not execute"),lock_root=Path(d)/"locks")
            self.assertEqual(result["state"],"recovery_required")
            self.assertEqual(bridge.ops,["save","load"])
            with self.assertRaises(DeviceBusy):
                with device_lock("emulator-5554",Path(d)/"locks"):pass
            with self.assertRaises(DeviceBusy):snapshot_campaign(store,bridge,"emulator-5554",apk,BRANCHES,True,inspector=lambda _: "com.test.app",lock_root=Path(d)/"locks")
            with self.assertRaises(ValueError):acknowledge_reset(store,bridge,"emulator-5554",False,Path(d)/"locks")
            result=acknowledge_reset(store,bridge,"emulator-5554",True,Path(d)/"locks")
            self.assertEqual(result["state"],"recovered")
            with device_lock("emulator-5554",Path(d)/"locks"):pass
