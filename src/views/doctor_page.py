"""Doctor screen (layout preview)."""
from collections.abc import Callable
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from models.app_state import AppState
from ui.routes import Page


class DoctorPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        register_button = QPushButton("register a routine")
        register_button.clicked.connect(lambda: navigate(Page.REGISTER_CAMERA))
        back_button = QPushButton("Back")
        back_button.clicked.connect(lambda: navigate(Page.HOME))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        title = QLabel("Doctor")
        title.setObjectName("heading")
        layout.addWidget(title)
        content = QHBoxLayout()
        register = QPushButton("register a routine")
        register.setObjectName("primaryButton")
        register.setMinimumHeight(72)
        content.addWidget(register, 1, Qt.AlignmentFlag.AlignCenter)
        routines = QVBoxLayout()
        routines.addWidget(QLabel("Registered routines"))
        empty = QLabel("No routines registered")
        empty.setObjectName("placeholder")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        routines.addWidget(empty, 1)
        routines.addWidget(QLabel("0 / 3"), alignment=Qt.AlignmentFlag.AlignRight)
        content.addLayout(routines, 1)
        layout.addLayout(content, 1)
        back = QPushButton("Back")
        controls = QHBoxLayout()
        controls.addWidget(back)
        layout.addLayout(controls)
