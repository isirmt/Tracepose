import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtCore import QAbstractAnimation, QObject, pyqtSignal
from PyQt6.QtMultimedia import QMediaRecorder
from PyQt6.QtWidgets import QApplication

from models.app_state import AppState
from views.register_camera_page import RegisterCameraPage


class FakeWorker(QObject):
    sample = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def shutdown(self):
        pass


def result(visible):
    points = [SimpleNamespace(x=0.5, y=0.5, visibility=1.0, presence=1.0) for _ in range(33)]
    if not visible:
        points[27].visibility = 0.0
    return SimpleNamespace(pose_landmarks=[points])


class DoctorFeetWarningTests(unittest.TestCase):
    def test_recording_warning_follows_pose_samples_and_resets(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as directory, \
                patch("views.register_camera_page.QMediaDevices") as devices, \
                patch("views.register_camera_page.QCamera"), \
                patch("views.register_camera_page.QMediaCaptureSession"):
            devices.defaultVideoInput.return_value.isNull.return_value = False
            page = RegisterCameraPage(AppState(Path(directory)), lambda _: None)
            page.setStyleSheet((Path(__file__).resolve().parents[1] / "src/ui/styles.qss").read_text(encoding="utf-8"))
            worker = FakeWorker()
            with patch.object(page.video, "start", side_effect=lambda: setattr(page.video, "worker", worker)):
                page.resize(800, 600)
                page.show()
                app.processEvents()
                self.assertTrue(page.video.status.isHidden())
                self.assertEqual(page.video.layout().contentsMargins().left(), 0)
                page.on_status(QMediaRecorder.RecorderState.RecordingState)
                app.processEvents()
                self.assertEqual(page.recording_text.text(), "REC")
                self.assertFalse(page.recording_icon.pixmap().isNull())
                self.assertTrue(page.recording_badge.isVisible())
                self.assertEqual(page.recording_pulse.state(), QAbstractAnimation.State.Running)
                page.recording_pulse.stop()
                page.recording_badge.graphicsEffect().setOpacity(1.0)
                app.processEvents()
                badge_position = page.recording_badge.mapTo(page, page.recording_badge.rect().topLeft())
                badge_image = page.grab().toImage()
                self.assertEqual(badge_image.pixelColor(badge_position.x() + 6, badge_position.y() + 12).name(), "#b91c1c")
                geometry = page.video.geometry()
                for ms in (0, 300, 600, 900, 1200):
                    worker.sample.emit(ms, result(False))
                self.assertTrue(page.feet_warning.isHidden())
                worker.sample.emit(1500, result(False))
                app.processEvents()
                self.assertFalse(page.feet_warning.isHidden())
                self.assertEqual(page.video.geometry(), geometry)
                page.feet_warning.animation.stop()
                page.feet_warning.graphicsEffect().setOpacity(1.0)
                app.processEvents()
                image = page.grab().toImage()
                position = page.feet_warning.mapTo(page, page.feet_warning.rect().topLeft())
                self.assertEqual(image.pixelColor(position.x() + 15, position.y() + 12).name(), "#fef3c7")
                worker.sample.emit(1550, result(True))
                self.assertTrue(page.feet_warning.isHidden())
                worker.failed.emit("test error")
                self.assertIn("test error", page.message.text())
                page.hide()
                self.assertIsNone(page.feet_warning.last_sample)
                page.clear_recording()
