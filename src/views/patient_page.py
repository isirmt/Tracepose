"""Routine practice screen (layout preview)."""
from collections.abc import Callable
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidget, QListWidgetItem, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from models.app_state import AppState
from ui.camera_preview import CameraPreview
from ui.routes import Page

def placeholder(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("placeholder")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    return label

class PatientPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        title = QLabel("Action name")
        title.setObjectName("heading")
        layout.addWidget(title)
        content = QHBoxLayout()
        content.addWidget(placeholder("Doctor's video\n(preview)"), 3)
        side = QVBoxLayout()
        self.camera_preview = CameraPreview()
        side.addWidget(self.camera_preview, 3)
        count = placeholder("0 / 10 times")
        side.addWidget(count, 1)
        self.items = QListWidget()
        self.items.setMaximumHeight(90)
        side.addWidget(self.items)
        state.routines_changed.connect(self.refresh)
        self.refresh()
        content.addLayout(side, 2)
        layout.addLayout(content, 1)
        controls = QHBoxLayout()
        back = QPushButton("Back")
        back.clicked.connect(lambda: navigate(Page.HOME))
        controls.addWidget(back)
        layout.addLayout(controls)


    def refresh(self):
        self.items.clear()
        for routine in self.state.routines:
            item = QListWidgetItem(routine.name, self.items)
            item.setData(Qt.ItemDataRole.UserRole, routine.routine_id)
