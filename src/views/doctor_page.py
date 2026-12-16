from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QComboBox, QDoubleSpinBox, QFormLayout, QMessageBox, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from models.app_state import AppState
from ui.routes import Page
from ui.pose_preview import ReviewDialog


class DoctorPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate
        self.setObjectName("styledPage")
        layout = QHBoxLayout(self)
        actions = QVBoxLayout()
        register = QPushButton("Register a Routine")
        title = QLabel("Doctor")
        title.setObjectName("heading")
        actions.addWidget(title)
        register.setObjectName("primaryButton")
        register.setMinimumHeight(72)
        register.clicked.connect(self.register)
        back = QPushButton("Back")
        back.clicked.connect(lambda: navigate(Page.HOME))
        actions.addStretch()
        actions.addWidget(register)
        self.video_directory = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.MoviesLocation
        )
        open_video = QPushButton("Open Video…")
        open_video.setShortcut(QKeySequence.StandardKey.Open)
        open_video.setToolTip("Register a routine from a video file on this computer (Ctrl+O)")
        open_video.clicked.connect(self.open_video)
        actions.addWidget(open_video)
        actions.addStretch()
        actions.addWidget(back)
        layout.addLayout(actions, 2)
        column = QVBoxLayout()
        self.heading = QLabel()
        column.addWidget(self.heading)
        self.items = QListWidget()
        column.addWidget(self.items)
        if state.load_errors:
            warning = QLabel("Some routines could not be loaded.")
            warning.setToolTip("\n".join(state.load_errors))
            column.addWidget(warning)
        layout.addLayout(column, 3)
        state.routines_changed.connect(self.refresh)
        self.refresh()

    def register(self):
        self.state.begin_registration()
        self.navigate(Page.ROUTINE_NAME)

    def open_video(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open Video", self.video_directory,
            "Video files (*.mp4 *.mov *.avi *.mkv *.m4v *.webm);;All files (*)",
        )
        if filename:
            path = Path(filename)
            self.video_directory = str(path.parent)
            # same steps as "Register a Routine", but the video comes from a file
            self.state.begin_registration()
            self.state.registration.recording = path
            self.state.registration.from_file = True
            self.navigate(Page.ROUTINE_NAME)

    def refresh(self):
        self.items.clear()
        self.heading.setText(f"Registered routines ({len(self.state.routines)})")
        for routine in self.state.routines:
            row = QWidget()
            layout = QHBoxLayout(row)
            name = QLabel(routine.name)
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setWordWrap(True)
            layout.addWidget(name, 1)
            if routine.exercise == "squat":
                layout.addWidget(QLabel(f"{routine.target_reps} reps"))
            if not routine.motion_template or not routine.motion_template.is_file():
                info = QLabel("Video only")
                info.setToolTip("No 3D template saved. You can still review the video.")
                layout.addWidget(info)
            review = QPushButton("Review")
            review.clicked.connect(lambda _, r=routine: self.review(r))
            layout.addWidget(review)
            remove = QPushButton("×")
            remove.setAccessibleName(f"Delete {routine.name}")
            remove.clicked.connect(lambda _, r=routine: self.remove(r))
            layout.addWidget(remove)
            item = QListWidgetItem(self.items)
            item.setSizeHint(row.sizeHint())
            self.items.setItemWidget(item, row)

    def review(self, source):
        dialog = ReviewDialog(source, self)
        dialog.exec()
        dialog.deleteLater()

    def remove(self, routine):
        answer = QMessageBox.question(self, "Delete routine", f"Delete {routine.name} and its video?")
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.state.delete_routine(routine.routine_id)
            except OSError as error:
                QMessageBox.warning(self, "Deletion error", str(error))


class RoutineNamePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate
        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(QLabel("Enter Routine Name"), alignment=Qt.AlignmentFlag.AlignCenter)
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Squat")
        self.name.setFixedWidth(360)
        layout.addWidget(self.name, alignment=Qt.AlignmentFlag.AlignCenter)
        settings = QWidget()
        settings.setFixedWidth(384)
        form = QFormLayout(settings)
        self.exercise = QComboBox()
        self.exercise.addItem("Squat · DTW comparison", "squat")
        self.exercise.addItem("Other · analyze demo only", "other")
        self.target = QSpinBox()
        self.target.setRange(1, 100)
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0.01, 10.0)
        self.threshold.setSingleStep(0.05)
        form.addRow("Exercise", self.exercise)
        form.addRow("Target reps", self.target)
        form.addRow("Max DTW distance", self.threshold)
        self.note = QLabel()
        self.note.setWordWrap(True)
        form.addRow(self.note)
        self.exercise.currentIndexChanged.connect(self.update_settings)
        layout.addWidget(settings, alignment=Qt.AlignmentFlag.AlignCenter)
        self.hint = QLabel()
        layout.addWidget(self.hint, alignment=Qt.AlignmentFlag.AlignCenter)
        next_button = QPushButton("Next")
        next_button.setEnabled(False)
        self.name.textChanged.connect(lambda text: next_button.setEnabled(bool(text.strip())))
        self.name.returnPressed.connect(next_button.click)
        next_button.clicked.connect(self.confirm)
        layout.addWidget(next_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        back = QPushButton("Back")
        back.clicked.connect(self.cancel)
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)

    def showEvent(self, event):
        super().showEvent(event)
        draft = self.state.registration
        self.name.setText(draft.name)
        self.exercise.setCurrentIndex(self.exercise.findData(draft.exercise))
        self.target.setValue(draft.target_reps)
        self.threshold.setValue(draft.dtw_threshold)
        self.update_settings()
        self.name.setFocus()
        if self.state.registration.from_file:
            self.hint.setText("Next: choose the part of the video to keep.")
        else:
            self.hint.setText("Recording starts automatically after Next.")

    def update_settings(self):
        enabled = self.exercise.currentData() == "squat"
        self.target.setEnabled(enabled)
        self.threshold.setEnabled(enabled)
        if enabled:
            self.note.setText("Use one complete squat per clip. A lower distance is a closer match. "
                              "The default is experimental.")
        else:
            self.note.setText("Clip one movement that returns to its starting pose. Check active "
                              "joints in Review. Patients can play the demo without scoring.")

    def cancel(self):
        self.state.begin_registration()
        self.navigate(Page.DOCTOR)

    def confirm(self):
        draft = self.state.registration
        draft.name = self.name.text().strip()
        draft.exercise = self.exercise.currentData()
        draft.target_reps = self.target.value()
        draft.dtw_threshold = self.threshold.value()
        if self.state.registration.from_file:
            self.navigate(Page.CLIPPING)
        else:
            self.navigate(Page.REGISTER_CAMERA)
