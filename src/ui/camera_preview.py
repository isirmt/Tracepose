"""Reusable camera preview with visibility-based camera management."""

from PyQt6.QtCore import Qt
from PyQt6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget


class CameraPreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent) # type: ignore
        self.camera = None
        self.capture_session = QMediaCaptureSession(self)
        self.video = QVideoWidget()
        self.capture_session.setVideoOutput(self.video)
        self.camera_message = QLabel("unable to start camera...")
        self.camera_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.camera_message.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.video, 1)
        layout.addWidget(self.camera_message)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            self.camera_message.setText("camera not found")
            return
        self.camera = QCamera(device, self)
        self.camera.errorOccurred.connect(self._on_camera_error)
        self.capture_session.setCamera(self.camera)
        self.camera_message.setText("")
        self.camera.start()

    def hideEvent(self, event) -> None:
        if self.camera is not None:
            self.camera.stop()
            self.capture_session.setCamera(None)
            self.camera.deleteLater()
            self.camera = None
        super().hideEvent(event)

    def _on_camera_error(self, error, error_string: str) -> None:
        self.camera_message.setText(f"unable to start camera: {error_string}")
