import os
import tempfile
from pathlib import Path
import unittest

try:
    from PySide6.QtCore import QBuffer, QIODevice, QPoint, Qt
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from aegis.desktop import Studio
    from aegis.evidence_view import EventTracks
    from aegis.typography import create_application, verify_text_rendering
except ImportError:
    QApplication = None

@unittest.skipIf(QApplication is None,"Desktop dependencies not installed")
class DesktopSmoke(unittest.TestCase):
    app = None
    def test_pages_and_empty_states(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        app = self.__class__.app = QApplication.instance() or create_application([])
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
                self.assertFalse(win.launchpad_surface.art.isNull())
                self.assertTrue(win.launchpad_scroll.viewport().width() >= win.launchpad_surface.width())
                if width == 1672:
                    self.assertEqual(win.launchpad_scroll.verticalScrollBar().maximum(), 0)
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


    def test_evidence_selection_and_capture_errors(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = self.__class__.app = QApplication.instance() or create_application([])
        with tempfile.TemporaryDirectory() as d:
            win = Studio(d)
            win.show()
            captures = []
            for color in ("#aa4422", "#3355cc"):
                image = QImage(16, 20, QImage.Format.Format_RGB32)
                image.fill(QColor(color))
                stream = QBuffer()
                stream.open(QIODevice.OpenModeFlag.WriteOnly)
                self.assertTrue(image.save(stream, "PNG"))
                captures.append(win.store.put(bytes(stream.data())))
            registered = ["b" * 64, "c" * 64]
            run = win.store.start("emulator-5554", "com.test.app", {})
            for index, (digest, state) in enumerate(zip(captures, registered)):
                hierarchy = win.store.put(f"hierarchy {index}".encode())
                win.store.append(run, "observation", {"step": index, "screenshot": digest, "state": state,
                                                       "hierarchy": hierarchy, "nodes": 2})
            win.store.append(run, "verdict", {"outcome": "fail", "expected": "Ready", "reason": "Missing",
                                               "evidence": hierarchy, "step": 1})
            win.store.finish(run, "failed", "test")
            win.refresh()
            win.go("Evidence Theater")
            app.processEvents()
            self.assertEqual(win.event_type.text(), "Contract fail")
            self.assertEqual(win.evidence_path.currentRow(), 1)
            self.assertEqual(win.event_tracks.current, win.timeline.currentRow())
            self.assertTrue(win.capture_pool.waitForDone(5000))
            app.processEvents()
            self.assertEqual(win.shot.original.toImage().pixelColor(0, 0), QColor("#3355cc"))
            self.assertEqual(win.before_capture.original.toImage().pixelColor(0, 0), QColor("#aa4422"))

            (win.store.blobs / captures[0]).write_bytes(b"Changed capture")
            win.select_state(registered[0])
            self.assertTrue(win.capture_pool.waitForDone(5000))
            app.processEvents()
            self.assertIn("integrity check failed", win.shot.text())
            self.assertIsNone(win.shot.original)
            win.timeline_slider.setFocus()
            QTest.keyClick(win.timeline_slider, Qt.Key.Key_Right)
            self.assertEqual(win.evidence_path.currentRow(), 1)
            self.assertTrue(win.capture_pool.waitForDone(5000))
            app.processEvents()
            self.assertEqual(win.shot.original.toImage().pixelColor(0, 0), QColor("#3355cc"))
            win.close()
            app.processEvents()


    def test_timeline_cycles_overlapping_events(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.__class__.app = QApplication.instance() or create_application([])
        tracks = EventTracks()
        tracks.resize(600, 142)
        tracks.set_events([
            {"kind": "started", "timestamp": 10.0},
            {"kind": "verdict", "timestamp": 20.0},
            {"kind": "finding", "timestamp": 20.005},
        ])
        visited = []
        tracks.selected.connect(visited.append)
        tracks.selected.connect(tracks.set_current)
        point = next(point for index, _, point in tracks.points() if index == 1)
        for _ in range(3):
            QTest.mouseClick(tracks, Qt.MouseButton.LeftButton, pos=QPoint(round(point.x()), round(point.y())))
        self.assertEqual(visited, [1, 2, 1])
