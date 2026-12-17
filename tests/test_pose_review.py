import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import cv2
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import QVideoFrame
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from models.app_state import AppState, Routine
from core.pose_sequence import PoseSequence, SequenceBuilder
from views.clipping_page import ClippingPage
from ui.pose_preview import LivePreview, ReviewDialog
from ui.routes import Page
from views.doctor_page import DoctorPage

VIDEO = Path(__file__).resolve().parents[1] / "dataset/raw_videos/squats/Squat 1.mp4"


class PoseReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_summary_roundtrip(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            state.registration.name = "Squat"
            state.registration.live_counts = (120, 90, 85, 60)
            video = state.new_clip_path()
            video.write_bytes(b"test")
            state.publish(video)
            routine, = AppState(Path(folder)).routines
            self.assertEqual(routine.live_counts, (120, 90, 85, 60))

    def test_preview(self):
        preview = LivePreview()
        preview.show()
        preview.start()
        builder = SequenceBuilder()
        preview.worker.sample.connect(builder.append)
        video = cv2.VideoCapture(str(VIDEO))
        try:
            ok, frame = video.read()
            self.assertTrue(ok)
            h, w = frame.shape[:2]
            image = QImage(frame.data, w, h, w*3, QImage.Format.Format_BGR888)
            preview.sink.setVideoFrame(QVideoFrame(image.convertToFormat(QImage.Format.Format_RGBA8888)))
            for _ in range(200):
                QTest.qWait(50)
                if preview.total:
                    break
            self.assertEqual(preview.detected, 1, preview.status.text())
            self.assertEqual(builder.finish().pose.shape, (1, 12, 3))
        finally:
            video.release()
            preview.shutdown()
            preview.close()
        self.assertIsNone(preview.worker)

    def test_trimmed_template(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            state.registration.name = "Squat"
            state.registration.recording = VIDEO
            state.registration.start_ms = 500
            state.registration.end_ms = 1500
            page = ClippingPage(state, lambda _: None)
            page.reps.append((500, 1500))
            page.submit()
            for _ in range(600):
                if page.output is None:
                    break
                QTest.qWait(50)
            self.assertIsNone(page.output, page.message.text())
            routine, = AppState(Path(folder)).routines
            seq = PoseSequence.load(routine.motion_template)
            self.assertIn("motion_profile", seq.metadata)
            self.assertTrue(seq.valid.any())
            self.assertEqual(seq.timestamp_ms[0], 0)
            self.assertLess(abs(int(seq.timestamp_ms[-1]) - 1000), 100)
            video = cv2.VideoCapture(str(routine.video_path))
            try:
                self.assertEqual(len(seq.pose), int(video.get(cv2.CAP_PROP_FRAME_COUNT)))
            finally:
                video.release()
                page.close()

    def test_open_video(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            moves = []
            doctor = DoctorPage(state, moves.append)
            with patch("views.doctor_page.QFileDialog.getOpenFileName") as choose:
                choose.return_value = ("", "")
                doctor.open_video()
                self.assertEqual(moves, [])
                choose.return_value = (str(VIDEO), "Video files")
                doctor.open_video()
            # Same first step as camera recording: ask for the name next.
            self.assertEqual(moves, [Page.ROUTINE_NAME])
            self.assertEqual(state.registration.recording, VIDEO)
            self.assertTrue(state.registration.from_file)
            self.assertEqual(doctor.video_directory, str(VIDEO.parent))
            self.assertFalse(state.routines)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_invalid_video(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.mp4"
            path.write_bytes(b"invalid")
            dialog = ReviewDialog(path, None)
            self.assertFalse(dialog.play.isEnabled())
            self.assertFalse(dialog.worker.isRunning())
            dialog.reject()

    def test_review(self):
        self.check_review(Routine("test", "Squat", VIDEO))

    def test_local_review(self):
        self.check_review(VIDEO)

    def check_review(self, source):
        dialog = ReviewDialog(source, None)
        dialog.show()
        try:
            expected = dialog.slider.maximum()+1
            for _ in range(1200):
                QTest.qWait(50)
                if not dialog.worker.isRunning():
                    break
            QTest.qWait(100)
            self.assertIsNotNone(dialog.poses, dialog.view.status.text())
            self.assertEqual(len(dialog.poses), expected)
            self.assertGreater(dialog.detected, 0)
            self.assertTrue(dialog.turn.isVisible(), dialog.profile_label.text())
            dialog.turn.click()
            self.assertGreater(dialog.slider.value(), 0)
            self.assertLess(dialog.slider.value(), expected - 1)
            dialog.slider.setValue(expected//2)
            dialog.overlay.click()
            dialog.play.click()
            dialog.advance()
            self.assertEqual(dialog.slider.value(), expected//2+1)
            self.assertGreater(dialog.complete, 0)
        finally:
            dialog.reject()
        self.assertFalse(dialog.video.isOpened())
