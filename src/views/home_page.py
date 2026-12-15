"""ホーム画面。"""

from collections.abc import Callable

from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from models.app_state import AppState
from ui.routes import Page


class HomePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate

        patient_button = QPushButton("Try a routine")
        patient_button.clicked.connect(lambda: self.navigate(Page.PATIENT))
        doctor_button = QPushButton("for doctor")
        doctor_button.clicked.connect(lambda: self.navigate(Page.DOCTOR))

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Home"))
        layout.addWidget(patient_button)
        layout.addWidget(doctor_button)
        layout.addStretch()

