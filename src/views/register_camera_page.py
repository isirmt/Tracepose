"""Register camera 画面。"""

from collections.abc import Callable

from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from models.app_state import AppState
from ui.routes import Page


class RegisterCameraPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        back_button = QPushButton("Back")
        back_button.clicked.connect(lambda: navigate(Page.HOME))

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Register camera"))
        layout.addWidget(back_button)
        layout.addStretch()
