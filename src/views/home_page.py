"""ホーム画面。"""

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from models.app_state import AppState
from ui.routes import Page


class HomePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate

        patient_button = QPushButton("Try a Routine")
        patient_button.setMinimumSize(250, 80)
        patient_button.clicked.connect(lambda: self.navigate(Page.PATIENT))
        doctor_button = QPushButton("For Doctor")
        doctor_button.clicked.connect(lambda: self.navigate(Page.DOCTOR))

        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(patient_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        layout.addWidget(doctor_button, alignment=Qt.AlignmentFlag.AlignRight)

