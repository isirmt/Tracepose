import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QLineEdit, QPushButton, QSpinBox

from models.app_state import AppState
from ui.main_window import MainWindow
from ui.routes import Page
from views.clipping_page import ClippingPage
from video_fixture import make_video

def video_seconds(path):
    capture = cv2.VideoCapture(str(path))
    seconds = capture.get(cv2.CAP_PROP_FRAME_COUNT) / capture.get(cv2.CAP_PROP_FPS)
    capture.release()
    return seconds


class OpenVideoFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.video_dir = TemporaryDirectory()
        cls.addClassCleanup(cls.video_dir.cleanup)
        cls.video = make_video(cls.video_dir.name)

    def wait_until(self, condition, tries=400):
        for _ in range(tries):
            if condition():
                return
            QTest.qWait(50)
        self.fail("timed out")

    def test_register_from_file(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            window = MainWindow(state)
            window.show()
            doctor, name, clip = (window.pages[p] for p in (Page.DOCTOR, Page.ROUTINE_NAME, Page.CLIPPING))
            click = lambda page, text: next(b for b in page.findChildren(QPushButton) if b.text() == text).click()
            size = self.video.stat().st_size

            window.navigate(Page.DOCTOR)
            with patch("views.doctor_page.QFileDialog.getOpenFileName", return_value=(str(self.video), "")):
                click(doctor, "Choose Video File")
            self.assertIs(window.stack.currentWidget(), name)
            self.assertEqual(name.findChildren(QLineEdit), [name.name])
            for widget in (QComboBox, QSpinBox, QDoubleSpinBox):
                self.assertFalse(name.findChildren(widget))
            name.name.setText("  Squat copy ")
            click(name, "Next")
            self.assertIs(window.stack.currentWidget(), clip)  # trimming page, not the camera
            self.assertEqual(clip.back.text(), "Back")
            clip.setStyleSheet((Path(__file__).resolve().parents[1] / "src/ui/styles.qss").read_text(encoding="utf-8"))
            self.wait_until(lambda: clip.start.maximum() > 0)
            self.wait_until(lambda: not clip.video.image.isNull())
            self.assertTrue(clip.rep_badge.isVisible())
            self.assertEqual(clip.video.start_time.x(), 0)
            self.assertEqual(clip.video.start_time.geometry().bottom(), clip.video.height() - 1)
            self.assertEqual(clip.video.end_time.geometry().right(), clip.video.width() - 1)
            self.assertEqual(clip.video.end_time.geometry().bottom(), clip.video.height() - 1)
            image = clip.video.grab().toImage()
            badge = clip.rep_badge.geometry()
            self.assertEqual(image.pixelColor(badge.left() + 6, badge.center().y()).name(), "#1f5966")
            self.wait_until(lambda: len(clip.timeline.frames) > 0)
            self.assertEqual(clip.timeline.duration, clip.start.maximum())

            click(clip, "Back")                                 # going back keeps the video
            self.assertIs(window.stack.currentWidget(), name)
            self.assertEqual(name.name.text(), "Squat copy")
            click(name, "Next")
            self.assertIs(window.stack.currentWidget(), clip)
            self.wait_until(lambda: clip.start.maximum() > 0)

            total = clip.start.maximum()
            clip.end.setValue(total // 2)
            self.assertFalse(clip.save.isEnabled())
            self.assertEqual(clip.save.objectName(), "primaryButton")
            self.assertTrue(clip.next.property("needsRep"))
            click(clip, "Mark as Rep")
            self.assertFalse(clip.next.property("needsRep"))
            click(clip, "Finish")
            self.wait_until(lambda: window.stack.currentWidget() is doctor)

            self.assertEqual([r.name for r in state.routines], ["Squat copy"])
            loaded, = AppState(Path(folder)).routines
            self.assertEqual((loaded.exercise, loaded.target_reps, loaded.dtw_threshold),
                             ("auto", 10, 0.30))
            self.assertEqual(doctor.items.count(), 1)
            saved = video_seconds(state.routines[0].video_path)
            self.assertAlmostEqual(saved, total / 2000, delta=0.6)
            self.assertEqual(self.video.stat().st_size, size)    # the original is untouched
            self.assertFalse(state.registration.from_file)

    def test_several_reps(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            window = MainWindow(state)
            window.show()
            state.registration.name = "Squat"
            state.registration.recording = self.video
            state.registration.from_file = True
            window.navigate(Page.CLIPPING)
            clip = window.pages[Page.CLIPPING]
            self.wait_until(lambda: clip.next.isEnabled())
            self.assertFalse(clip.save.isEnabled())
            self.assertFalse(clip.undo.isEnabled())
            self.assertEqual(clip.rep_badge.text(), "Rep #1")

            clip.end.setValue(2000)
            clip.next.click()
            self.assertEqual(clip.rep_badge.text(), "Rep #2")
            self.assertEqual(clip.start.value(), 2000)  # starts where rep 1 ended
            self.assertFalse(clip.next.isEnabled())
            clip.end.setValue(4000)
            clip.next.click()
            self.assertTrue(clip.undo.isEnabled())
            clip.undo.click()
            self.assertEqual(clip.reps, [(0, 2000)])
            self.assertEqual((clip.start.value(), clip.end.value()), (2000, 4000))
            self.assertEqual(clip.rep_badge.text(), "Rep #2")
            clip.next.click()
            clip.end.setValue(6000)  # An unconfirmed selection is not saved.
            clip.save.click()  # "Finish": the untouched rest is not saved
            self.wait_until(lambda: window.stack.currentWidget() is window.pages[Page.DOCTOR], 1200)

            self.assertEqual(sorted(r.name for r in state.routines), ["Squat"])
            self.assertEqual(len(list(Path(folder).glob("reps/*/rep*.mp4"))), 2)
            for routine in state.routines:
                self.assertEqual(routine.exercise, "auto")
                self.assertAlmostEqual(video_seconds(routine.video_path), 2, delta=0.3)

    def test_undo_removes_already_exported_rep_after_failure(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            page = ClippingPage(AppState(root), lambda _: None)
            page.start.setRange(0, 5000)
            page.end.setRange(0, 5000)
            clip = root / "rep1.mp4"
            template = clip.with_suffix(".template")
            clip.write_bytes(b"video")
            template.write_bytes(b"template")
            page.reps = [(500, 1500)]
            page.saved = 1
            page.clips = [clip]
            page.undo_rep()
            self.assertEqual(page.reps, [])
            self.assertEqual(page.saved, 0)
            self.assertFalse(clip.exists())
            self.assertFalse(template.exists())
            self.assertEqual((page.start.value(), page.end.value()), (500, 1500))
            self.assertFalse(page.save.isEnabled())
            self.assertFalse(page.undo.isEnabled())
            page.close()


if __name__ == "__main__":
    unittest.main()
