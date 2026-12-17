import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication

from models.app_state import AppState
from ui.pose_preview import ReviewDialog
from ui.routes import Page
from views.doctor_page import DoctorPage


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

    def test_open_video(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            moves = []
            doctor = DoctorPage(state, moves.append)
            video = Path(folder) / "selected.mp4"
            with patch("views.doctor_page.QFileDialog.getOpenFileName") as choose:
                choose.return_value = ("", "")
                doctor.open_video()
                self.assertEqual(moves, [])
                choose.return_value = (str(video), "Video files")
                doctor.open_video()
            # Same first step as camera recording: ask for the name next.
            self.assertEqual(moves, [Page.ROUTINE_NAME])
            self.assertEqual(state.registration.recording, video)
            self.assertTrue(state.registration.from_file)
            self.assertEqual(doctor.video_directory, str(video.parent))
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

