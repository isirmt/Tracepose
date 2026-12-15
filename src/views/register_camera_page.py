"""Register camera 画面。"""

from collections.abc import Callable

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from models.app_state import AppState
from ui.camera_preview import CameraPreview
from ui.routes import Page


class RegisterCameraPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.camera_preview = CameraPreview()

        back_button = QPushButton("Back")
        back_button.clicked.connect(lambda: navigate(Page.HOME))

        controls = QVBoxLayout()
        controls.addWidget(QLabel("Register camera"))
        controls.addWidget(back_button)
        controls.addStretch()

        layout = QHBoxLayout(self)
        layout.addWidget(self.camera_preview, 1)
        layout.addLayout(controls, 1)

