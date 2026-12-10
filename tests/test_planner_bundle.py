import json
import random
import tempfile
import unittest
import zipfile
from pathlib import Path
from aegis.planner import novelty, model_choice
from aegis.store import Store
from aegis.bundle import export_bundle, verify_bundle
class PlannerBundle(unittest.TestCase):
    def test_model_boundary(self):
        actions=[(1,2,"id1","secret text","secret desc"),(3,4,"id2","secret text","")]
        def fake(data):
            self.assertNotIn("secret",json.dumps(data))
            return {"message":{"content":'{"index":1}'}}
        self.assertEqual(model_choice(actions,"local:test",fake),actions[1])
        for value in ['{"index":true}','{"index":-1}','{"index":2}','{"index":0,"command":"shell"}']:
            with self.assertRaises(ValueError):model_choice(actions,"local:test",lambda d:{"message":{"content":value}})
        self.assertEqual(novelty(actions,{("s",actions[0])},random.Random(42)),actions[1])
    def test_verify_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(d);r=s.start("emulator-5554","com.test.app",{})
            digest=s.put(b"capture")
            s.append(r,"observation",{"screenshot":digest,"hierarchy":digest})
            s.finish(r,"observed","done")
            path=export_bundle(s,r,Path(d)/"ok.zip")
            self.assertEqual(verify_bundle(path)["verified_blobs"],1)
            bad=Path(d)/"bad.zip"
            with zipfile.ZipFile(path) as src,zipfile.ZipFile(bad,"w") as dst:
                for n in src.namelist():dst.writestr(n,b"tampered" if n.startswith("blobs/") else src.read(n))
            with self.assertRaises(ValueError):verify_bundle(bad)
