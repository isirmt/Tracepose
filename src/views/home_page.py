"""Home screen."""
from collections.abc import Callable
from PyQt6.QtCore import QTime, Qt
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.button import Button
from ui.page_title import PageTitle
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
        doctor_button = Button("for doctor", rounded=False)
        doctor_button.setObjectName("doctorButton")
        doctor_button.set_icon("user-round-stethoscope", 24)
        doctor_button.setMinimumSize(150, 64)
        doctor_button.clicked.connect(lambda: navigate(Page.DOCTOR))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addSpacing(24)
        heading = QHBoxLayout()
        heading.addSpacing(24)
        self.greeting = PageTitle("")
        self.greeting.label.setWordWrap(True)
        self.greeting.layout().setStretch(0, 1)
        heading.addWidget(self.greeting)
        heading.addSpacing(24)
        layout.addLayout(heading)
        layout.addStretch()
        layout.addWidget(patient_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(doctor_button)
        layout.addLayout(bottom)

    def showEvent(self, event):
        super().showEvent(event)
        hour = QTime.currentTime().hour()
        greeting = "Good morning!" if 5 <= hour < 11 else "Good afternoon!" if 11 <= hour < 18 else "Good evening!"
        self.greeting.label.setText(f"{greeting}\nLet's get moving today!")
