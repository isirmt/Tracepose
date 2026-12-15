"""Register camera 画面。"""

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from models.app_state import AppState
from ui.routes import Page


class RegisterCameraPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.camera = None
        self.capture_session = QMediaCaptureSession(self)
        self.video = QVideoWidget()
        self.capture_session.setVideoOutput(self.video)
        self.camera_message = QLabel("カメラを起動しています…")
        self.camera_message.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.camera_area = QVBoxLayout()
        self.camera_area.addWidget(self.video, 1)
        self.camera_area.addWidget(self.camera_message)

        back_button = QPushButton("Back")
        back_button.clicked.connect(lambda: navigate(Page.HOME))

        controls = QVBoxLayout()
        controls.addWidget(QLabel("Register camera"))
        controls.addWidget(back_button)
        controls.addStretch()

        layout = QHBoxLayout(self)
        layout.addLayout(self.camera_area, 1)
        layout.addLayout(controls, 1)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            self.camera_message.setText("カメラが見つかりません。")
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
        self.camera_message.setText(f"カメラを利用できません: {error_string}")
