import unittest
try:
    from PySide6.QtGui import QImage,QColor
    from PySide6.QtCore import QByteArray,QBuffer,QIODevice
    from aegis.visual import compare_png
except ImportError:
    QImage=None

@unittest.skipIf(QImage is None,"Desktop dependencies unavailable")
class VisualMask(unittest.TestCase):
    def encode(self,image):
        data=QByteArray();b=QBuffer(data);b.open(QIODevice.OpenModeFlag.WriteOnly);self.assertTrue(image.save(b,"PNG"));return bytes(data)
    def test_exact_mask(self):
        a=QImage(4,3,QImage.Format.Format_RGBA8888);a.fill(QColor("black"))
        b=a.copy();b.setPixelColor(0,0,QColor("white"))
        result=compare_png(self.encode(a),self.encode(b),True)
        self.assertEqual(result["changed"],1);self.assertEqual(result["pixels"],12)
        mask=QImage.fromData(result["mask_png"])
        self.assertEqual(mask.pixelColor(0,0).name(),"#ff6491")
        self.assertEqual(mask.pixelColor(1,0).name(),"#161828")
