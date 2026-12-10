import tempfile
import threading
import unittest
from pathlib import Path
from aegis.adb import Bridge, BridgeError, actions_for, parse_devices, parse_nodes, PNG
from aegis.engine import RunSpec, execute
from aegis.store import Store

PKG = "com.aegis.fixture"
XML = b'<hierarchy><node package="com.aegis.fixture" class="android.widget.Button" resource-id="go" clickable="true" enabled="true" bounds="[0,0][100,100]"/></hierarchy>'

class Fake:
    def ready(self,s): pass
    def identity(self,s): return {"api":"35"}
    def device(self,*args): return "12-10 14:00:00.000"
    def installed(self,*args): return True
    def launch(self,*args): return "Events injected: 1"
    def foreground(self,*args,**kwargs): return PKG
    def screenshot(self,*args): return PNG+b"x"*32
    def hierarchy(self,*args): return XML
    def tap(self,*args): pass
    def crash_buffer(self,*args): return ""

class TestEngine(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def test_devices(self):
        d=parse_devices("List of devices attached\nemulator-5554 device product:x\nabc unauthorized\n")
        self.assertEqual([x.state for x in d],["device","unauthorized"])
    def test_reject_invalid(self):
        for spec in [RunSpec("a;bad",PKG,authorized=True), RunSpec("emulator-5554","x;bad",authorized=True),
                     RunSpec("phone",PKG,steps=1,authorized=True),RunSpec("emulator-5554",PKG)]:
            with self.assertRaises(ValueError): spec.validate()
    def test_xml(self):
        self.assertEqual(actions_for(parse_nodes(XML),PKG)[0][:2],(50,50))
        self.assertEqual(actions_for(parse_nodes(XML),"com.other"),[])
        with self.assertRaises(BridgeError): parse_nodes(b"<!DOCTYPE x><hierarchy/>")
    def test_observation(self):
        run=execute(RunSpec("emulator-5554",PKG,steps=1,authorized=True),self.store,Fake())
        r=self.store.report(run)
        self.assertEqual(r["run"]["state"],"observed")
        self.assertTrue(r["evidence_integrity"])
        self.assertEqual(r["release_gate"],"not_certified")
        self.assertEqual(sum(e["kind"]=="observation" for e in r["events"]),2)
        self.assertEqual([e["seq"] for e in r["events"]],list(range(1,len(r["events"])+1)))
        blob=next(e["payload"]["screenshot"] for e in r["events"] if e["kind"]=="observation")
        (self.store.blobs/blob).write_bytes(b"tampered")
        self.assertFalse(self.store.report(run)["evidence_integrity"])
    def test_crash(self):
        f=Fake()
        f.crash_buffer=lambda *args:"FATAL EXCEPTION: main\nProcess: "+PKG+", PID: 123\n"
        run=execute(RunSpec("emulator-5554",PKG,authorized=True),self.store,f)
        self.assertEqual(self.store.report(run)["run"]["state"],"failed")
    def test_waits_for_launch_visibility_without_retrying_actions(self):
        f = Fake()
        checks = iter([None, "com.android.launcher", PKG])
        launch_calls = []
        taps = []
        f.foreground = lambda *args, **kwargs: next(checks, PKG)
        f.launch = lambda *args: launch_calls.append(args)
        f.tap = lambda *args: taps.append(args)
        run = execute(RunSpec("emulator-5554", PKG, steps=1, authorized=True), self.store, f)
        self.assertEqual(self.store.report(run)["run"]["state"], "observed")
        self.assertEqual(len(launch_calls), 1)
        self.assertEqual(len(taps), 1)

    def test_unknown_foreground(self):
        f=Fake()
        f.foreground=lambda *args, **kwargs:None
        run=execute(RunSpec("emulator-5554",PKG,authorized=True),self.store,f)
        self.assertEqual(self.store.report(run)["run"]["state"],"inconclusive")
    def test_cancel(self):
        cancel=threading.Event();cancel.set()
        run=execute(RunSpec("emulator-5554",PKG,authorized=True),self.store,Fake(),cancel)
        self.assertEqual(self.store.report(run)["run"]["state"],"cancelled")
    def test_lease_and_terminal(self):
        r=self.store.start("emulator-5554",PKG,{})
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError): self.store.start("emulator-5554",PKG,{})
        self.store.finish(r,"interrupted","test")
        with self.assertRaises(RuntimeError): self.store.finish(r,"observed","invalid")
        with self.assertRaises(RuntimeError): self.store.append(r,"late",{})
        self.store.start("emulator-5554",PKG,{})
    def test_explicit_contract_and_bundle(self):
        import zipfile,json
        from aegis.bundle import export_bundle
        f=Fake()
        f.hierarchy=lambda *args:XML.replace(b'clickable="true"',b'text="Ready" clickable="true"')
        run=execute(RunSpec("emulator-5554",PKG,authorized=True,expected_text="Ready"),self.store,f)
        result=self.store.report(run)
        self.assertEqual(next(e["payload"]["outcome"] for e in result["events"] if e["kind"]=="verdict"),"pass")
        path=Path(self.tmp.name)/"evidence.zip"
        export_bundle(self.store,run,path)
        with zipfile.ZipFile(path) as z:
            m=json.loads(z.read("manifest.json"))
            import hashlib
            for digest in m["sha256"]:
                self.assertEqual(hashlib.sha256(z.read("blobs/"+digest)).hexdigest(),digest)
        with self.assertRaises(FileExistsError):export_bundle(self.store,run,path)
        run=execute(RunSpec("emulator-5554",PKG,authorized=True,expected_text="Wrong"),self.store,f)
        self.assertEqual(self.store.report(run)["run"]["state"],"failed")

    def test_identity_mismatch(self):
        with self.assertRaises(ValueError):
            execute(RunSpec("emulator-5554",PKG,apk="missing.apk",authorized=True),
                    self.store,Fake(),inspector=lambda p:"com.other")
        self.assertEqual(self.store.runs(),[])
