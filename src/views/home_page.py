"""Home screen."""
from collections.abc import Callable
from pathlib import Path
from PyQt6.QtCore import QTime, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.button import Button
from ui.page_title import PageTitle
from ui.sky_panel import SkyPanel, time_period
from models.app_state import AppState
from ui.routes import Page

class HomePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        patient_button = Button("Try a routine")
        patient_button.setObjectName("primaryButton")
        patient_button.setMinimumSize(360, 80)
        icons = QHBoxLayout(patient_button)
        icons.setContentsMargins(20, 0, 20, 0)
        icon_folder = Path(__file__).resolve().parent.parent / "assets" / "icons"
        walking = QLabel()
        walking.setPixmap(QIcon(str(icon_folder / "person-walking-white.svg")).pixmap(24, 24))
        walking.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        icons.addWidget(walking)
        icons.addStretch()
        running = QLabel()
        running.setPixmap(QIcon(str(icon_folder / "person-running.svg")).pixmap(24, 24))
        running.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        icons.addWidget(running)
        patient_button.clicked.connect(lambda: navigate(Page.PATIENT))
        doctor_button = Button("for doctor", rounded=False)
        doctor_button.setObjectName("doctorButton")
        doctor_button.set_icon("user-round-stethoscope", 24)
        doctor_button.setMinimumSize(150, 64)
        doctor_button.clicked.connect(lambda: navigate(Page.DOCTOR))
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.sky = SkyPanel()
        outer.addWidget(self.sky, 1)
        self.content = QWidget()
        outer.addWidget(self.content, 3)
        layout = QVBoxLayout(self.content)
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
        period = time_period(hour)
        greeting = {"morning": "Good morning!", "afternoon": "Good afternoon!", "evening": "Good evening!"}[period]
        self.sky.set_hour(hour)
        self.greeting.label.setText(f"{greeting}\nLet's get moving today!")
