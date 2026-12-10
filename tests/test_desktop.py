import os
import tempfile
from pathlib import Path
import unittest

try:
    from PySide6.QtWidgets import QApplication
    from aegis.desktop import Studio
except ImportError:
    QApplication = None

@unittest.skipIf(QApplication is None,"Desktop dependencies not installed")
class DesktopSmoke(unittest.TestCase):
    def test_pages_and_empty_states(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            win=Studio(d)
            win.show()
            for name in win.pages:
                win.go(name)
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(),win.pages[name])
                out=Path("build/ui-verification");out.mkdir(parents=True,exist_ok=True)
                self.assertTrue(win.grab().save(str(out/(name.lower().replace(" ","-")+".png"))))
            self.assertEqual(len(win.pages),15)
            self.assertEqual(win.release_state.text(),"NOT CERTIFIED")
            self.assertEqual(win.metrics[0].text(),"0")
            win.close()
            app.processEvents()
