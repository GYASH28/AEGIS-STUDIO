import os
import tempfile
from pathlib import Path
import unittest

try:
    from PySide6.QtWidgets import QApplication
    from aegis.desktop import Studio
    from aegis.typography import create_application, verify_text_rendering
except ImportError:
    QApplication = None

@unittest.skipIf(QApplication is None,"Desktop dependencies not installed")
class DesktopSmoke(unittest.TestCase):
    def test_pages_and_empty_states(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        app=QApplication.instance() or create_application([])
        with tempfile.TemporaryDirectory() as d:
            win=Studio(d)
            win.show()
            for name in win.pages:
                win.go(name)
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(),win.pages[name])
                out=Path("build/ui-verification");out.mkdir(parents=True,exist_ok=True)
                self.assertTrue(win.grab().save(str(out/(name.lower().replace(" ","-")+".png"))))
            for widget in (win.nav["Launchpad"], win.home_latest):
                widget.ensurePolished()
                verify_text_rendering(widget.font())
            self.assertEqual(len(win.pages),15)
            self.assertEqual(win.release_state.text(),"NOT CERTIFIED")
            self.assertEqual(win.metrics[0].text(),"0")
            win.go("Launchpad")
            for width,height in [(1672,941),(1440,900),(1120,690)]:
                win.resize(width,height);app.processEvents()
                self.assertTrue(win.grab().save(str(out/("launchpad-"+str(width)+".png"))))
                self.assertGreaterEqual(win.home_project.width(),0)
                self.assertEqual(win.home_latest.text(),"—")
            r=win.store.start("emulator-5554","com.test.app",{})
            win.store.append(r,"action",{"type":"launch"});win.store.finish(r,"observed","test")
            win.refresh();win.go("Launchpad");win.resize(1672,941);app.processEvents()
            self.assertEqual(win.home_project.text(),"com.test.app")
            self.assertEqual(win.metrics[0].text(),"1")
            self.assertTrue(win.grab().save(str(out/"launchpad-test-ledger.png")))
            win.go("Evidence Theater");app.processEvents()
            self.assertEqual(win.global_run.currentData(),r)
            win.timeline_slider.setValue(2);self.assertEqual(win.timeline.currentRow(),2)
            self.assertIn("finished",win.inspector.toPlainText())
            win.toggle_playback();self.assertTrue(win.play_timer.isActive())
            win.go("Launchpad");self.assertFalse(win.play_timer.isActive())
            win.close()
            app.processEvents()
