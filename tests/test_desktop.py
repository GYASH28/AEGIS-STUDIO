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
            r=win.store.start("emulator-5554","com.test.app",{})
            win.store.append(r,"action",{"type":"launch"});win.store.finish(r,"observed","test")
            win.refresh();win.go("Evidence Theater");app.processEvents()
            self.assertEqual(win.global_run.currentData(),r)
            win.timeline_slider.setValue(2);self.assertEqual(win.timeline.currentRow(),2)
            self.assertIn("finished",win.inspector.toPlainText())
            win.toggle_playback();self.assertTrue(win.play_timer.isActive())
            win.go("Launchpad");self.assertFalse(win.play_timer.isActive())
            win.close()
            app.processEvents()
