import tempfile
import unittest
from aegis.store import Store
from aegis.baselines import Baselines
try:
    from PySide6.QtGui import QImage,QColor
    from PySide6.QtCore import QByteArray,QBuffer,QIODevice
except ImportError:QImage=None

@unittest.skipIf(QImage is None,"Desktop dependencies unavailable")
class VisualBaselines(unittest.TestCase):
    def test_versions_and_threshold(self):
        def encode(color):
            im=QImage(4,4,QImage.Format.Format_RGBA8888);im.fill(QColor(color))
            data=QByteArray();buf=QBuffer(data);buf.open(QIODevice.OpenModeFlag.WriteOnly);im.save(buf,"PNG");return bytes(data)
        with tempfile.TemporaryDirectory() as d:
            store=Store(d);baselines=Baselines(store)
            def run(color,digest,api="35"):
                rid=store.start("emulator-5554","com.example.app",{"apk_sha256":digest})
                store.append(rid,"device",{"api":api,"fingerprint":"same","model":"test"})
                store.append(rid,"observation",{"step":0,"state":"state","screenshot":store.put(encode(color)),"hierarchy":store.put(b"fixture")})
                store.finish(rid,"observed","done");return rid
            a=run("black","a"*64);b=run("white","b"*64)
            with self.assertRaises(ValueError):baselines.approve("home",a,0,0,False)
            self.assertEqual(baselines.approve("home",a,0,0,True)["revision"],1)
            self.assertEqual(baselines.approve("home",b,0,0,True)["revision"],2)
            self.assertEqual(baselines.compare("home",1,b,0)["outcome"],"review_required")
            self.assertEqual(baselines.compare("home",2,b,0)["outcome"],"within_threshold")
            with self.assertRaises(ValueError):baselines.compare("home",1,run("black","c"*64,"30"),0)
