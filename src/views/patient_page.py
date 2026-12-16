"""Live squat practice. Completed attempts are independent of scoring."""
from collections.abc import Callable
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QListWidget, QListWidgetItem, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from core.squat import SquatTracker
from models.app_state import AppState
from ui.camera_preview import CameraPreview
from ui.routes import Page


class PatientPage(QWidget):
    repetition_completed = pyqtSignal(object, object)

    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        title = QLabel("Squat counter")
        title.setObjectName("heading")
        layout.addWidget(title)
        content = QHBoxLayout()
        self.camera_preview = CameraPreview()
        self.camera_preview.sample.connect(self.on_sample)
        self.camera_preview.unavailable.connect(self.unavailable)
        content.addWidget(self.camera_preview, 3)
        side = QVBoxLayout()
        self.count = QLabel()
        self.count.setObjectName("heading")
        side.addWidget(self.count)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        side.addWidget(self.hint)
        self.toggle = QPushButton()
        self.reset()
        self.toggle.setEnabled(False)
        self.toggle.clicked.connect(self.toggle_counting)
        side.addWidget(self.toggle)
        side.addStretch()
        side.addWidget(QLabel("Registered routines"))
        self.items = QListWidget()
        self.items.setMaximumHeight(90)
        side.addWidget(self.items)
        state.routines_changed.connect(self.refresh)
        self.refresh()
        self.items.currentItemChanged.connect(self.reset)
        content.addLayout(side, 2)
        layout.addLayout(content, 1)
        controls = QHBoxLayout()
        back = QPushButton("Back")
        back.clicked.connect(lambda: navigate(Page.HOME))
        controls.addWidget(back)
        layout.addLayout(controls)

    def toggle_counting(self):
        if self.tracker is None:
            self.reset()
            self.tracker = SquatTracker()
            self.toggle.setText("Stop counting")
            self.hint.setText("Stand still to set your starting position.")
        else:
            self.tracker = None
            self.toggle.setText("Start again")
            self.hint.setText("Stopped. Starting again resets the count.")

    def reset(self):
        self.tracker = None
        self.completed = 0
        self.count.setText("0 reps")
        self.toggle.setText("Start counting")
        self.hint.setText("Keep your whole body in view. A 45° camera angle works best.")

    def unavailable(self):
        self.tracker = None
        self.toggle.setEnabled(False)
        self.hint.setText("Camera or pose detection unavailable.")

    def hideEvent(self, event):
        self.reset()
        self.toggle.setEnabled(False)
        super().hideEvent(event)

    def on_sample(self, ms, result):
        self.toggle.setEnabled(True)
        if self.tracker is None:
            return
        completed = self.tracker.append(ms, result)
        detector = self.tracker.detector
        if detector.last_valid != ms:
            self.hint.setText("Move into view so both hips are visible.")
        elif detector.standing_y is None:
            self.hint.setText("Stand still to set your starting position.")
        elif detector.reached_bottom:
            self.hint.setText("Return to standing to complete the rep.")
        else:
            self.hint.setText("Ready for a squat.")
        if completed:
            self.completed += 1
            self.count.setText("1 rep" if self.completed == 1 else f"{self.completed} reps")
            self.repetition_completed.emit(*completed)

    def refresh(self):
        self.items.clear()
        for routine in self.state.routines:
            item = QListWidgetItem(routine.name, self.items)
            item.setData(Qt.ItemDataRole.UserRole, routine.routine_id)
