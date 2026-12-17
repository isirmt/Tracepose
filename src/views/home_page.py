"""Home screen."""
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.button import Button
from models.app_state import AppState
from ui.routes import Page

class HomePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        patient_button = Button("Try a routine")
        patient_button.setObjectName("primaryButton")
        patient_button.setMinimumSize(240, 80)
        patient_button.clicked.connect(lambda: navigate(Page.PATIENT))
        doctor_button = Button("for doctor")
        doctor_button.setObjectName("doctorButton")
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "user-round-stethoscope.svg"
        doctor_button.setIcon(QIcon(str(icon_path)))
        doctor_button.setIconSize(QSize(24, 24))
        doctor_button.setMinimumSize(150, 64)
        doctor_button.clicked.connect(lambda: navigate(Page.DOCTOR))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()
        layout.addWidget(patient_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(doctor_button)
        layout.addLayout(bottom)
