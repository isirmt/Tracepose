import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from imageio_ffmpeg import get_ffmpeg_exe, read_frames
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtMultimedia import QMediaRecorder
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from models.app_state import AppState
from core.routine_validation import routine_problem
from views.reps_page import rep_clips
from ui.main_window import MainWindow
from ui.routes import Page


class DoctorFlow(unittest.TestCase):
    def test_registration(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            root = Path(folder)
            state = AppState(root)
            window = MainWindow(state)
            window.show()
            doctor = window.pages[Page.DOCTOR]
            patient = window.pages[Page.PATIENT]
            name = window.pages[Page.ROUTINE_NAME]
            camera = window.pages[Page.REGISTER_CAMERA]
            clip = window.pages[Page.CLIPPING]
            window.navigate(Page.DOCTOR)
            doctor.register()
            name.name.setText("   ")
            button = next(b for b in name.findChildren(QPushButton) if b.text() == "Next")
            self.assertEqual(name.objectName(), "styledPage")
            self.assertEqual(button.objectName(), "primaryButton")
            self.assertEqual(name.width() - button.geometry().right() - 1, 12)
            self.assertEqual(name.height() - button.geometry().bottom() - 1, 12)
            self.assertFalse(button.isEnabled())
            name.name.setText("  Knee Raise  ")
            with patch("views.register_camera_page.QMediaDevices") as devices:
                devices.defaultVideoInput.return_value.isNull.return_value = True
                button.click()
            self.assertEqual(camera.title.text(), "Knee Raise")
            self.assertEqual((camera.title.x(), camera.title.y(), camera.title.width()), (0, 0, camera.width()))
            self.assertFalse(camera.stop.isEnabled())
            self.assertFalse(state.routines)
            source = root / "input.mp4"
            subprocess.run([get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi",
                            "-i", "testsrc2=size=320x240:duration=2:rate=25",
                            "-c:v", "libx264", str(source)], check=True)
            with patch.object(camera, "recorder") as recorder:
                recorder.actualLocation.return_value = QUrl.fromLocalFile(str(source))
                recorder.recorderState.return_value = QMediaRecorder.RecorderState.StoppedState
                camera.finish(Page.CLIPPING)
            self.assertEqual((clip.title.x(), clip.title.y(), clip.title.width()), (0, 0, clip.width()))
            for _ in range(100):
                if clip.next.isEnabled():
                    break
                QTest.qWait(50)
            self.assertTrue(clip.next.isEnabled(), clip.message.text())
            self.assertFalse(clip.save.isEnabled())
            clip.start.setValue(500)
            clip.end.setValue(400)
            self.assertFalse(clip.save.isEnabled())
            clip.end.setValue(1500)
            clip.next.click()
            self.assertTrue(clip.save.isEnabled())
            def fail_export(*_):
                self.assertTrue(clip.saving)
                self.assertTrue(clip.save_progress.isVisible())
                self.assertIn("Saving rep 1 of 1", clip.save_progress.log.toPlainText())
                raise OSError("test failure")

            with patch("views.clipping_page.export_clip", side_effect=fail_export):
                clip.save.click()
            self.assertFalse(state.routines)
            self.assertFalse(clip.saving)
            self.assertTrue(clip.save_progress.isHidden())
            self.assertIn("test failure", clip.message.text())
            self.assertTrue(clip.save.isEnabled())
            self.assertEqual(state.registration.recording, source)
            clip.save.click()
            for _ in range(200):
                if window.stack.currentWidget() is doctor:
                    break
                QTest.qWait(50)
            self.assertIs(window.stack.currentWidget(), doctor, clip.message.text())
            self.assertEqual(doctor.items.count(), 1)
            routine, = AppState(root).routines
            self.assertEqual(routine.name, "Knee Raise")
            self.assertEqual(routine.exercise, "auto")
            if routine_problem(routine, rep_clips(routine, state.directory)):
                self.assertEqual(patient.items.count(), 0)
            else:
                self.assertEqual(patient.items.item(0).data(Qt.ItemDataRole.UserRole), routine.routine_id)
            frames = read_frames(str(routine.video_path))
            self.assertAlmostEqual(next(frames)["duration"], 1, delta=0.05)
            frames.close()
            state.delete_routine(routine.routine_id)
            self.assertFalse(AppState(root).routines)
            self.assertFalse(routine.video_path.exists())
            self.assertEqual(patient.items.count(), 0)
            window.close()
            app.processEvents()
