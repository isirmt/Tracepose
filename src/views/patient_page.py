"""Free squat counting and routine-based practice with asynchronous DTW."""
from collections.abc import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from ui.button import BackButton, Button
from ui.page_title import PageTitle

from core.motion_profile import JOINT_NAMES
from core.motion_tracker import MotionTracker
from core.squat import SquatTracker
from models.app_state import AppState
from ui.camera_preview import CameraPreview
from ui.practice_worker import PracticeWorker
from ui.repetition_progress import RepetitionProgress
from ui.routine_demo import RoutineDemo
from ui.routes import Page
from views.practice_results import PracticeResults


class PatientPage(QWidget):
    repetition_completed = pyqtSignal(object, object)

    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.setObjectName("styledPage")
        self.worker = None
        self.routine = None
        self.camera_ready = False
        self.stack = QStackedWidget()
        self.selection = QWidget()
        self.practice = QWidget()
        self.practice.setObjectName("squatPractice")
        self.results = PracticeResults()
        self.stack.addWidget(self.selection)
        self.stack.addWidget(self.practice)
        self.stack.addWidget(self.results)
        self.results.choose.clicked.connect(self.clear_selection)
        self.results.retry.clicked.connect(lambda: self.select_routine(self.target.value()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 24, 12)
        layout.addWidget(self.stack, 1)
        selection_layout = QVBoxLayout(self.selection)
        selection_layout.setContentsMargins(0, 0, 0, 0)
        selection_layout.addWidget(PageTitle("Movement practice", icon="person-walking"))
        self.items = QListWidget()
        self.items.setAccessibleName("Registered routines")
        self.items.itemSelectionChanged.connect(self.select_routine)
        selection_layout.addWidget(self.items, 1)
        selection_back = BackButton()
        selection_back.clicked.connect(lambda: navigate(Page.HOME))
        selection_layout.addWidget(selection_back, alignment=Qt.AlignmentFlag.AlignLeft)
        body = QVBoxLayout(self.practice)
        body.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        title = PageTitle("Movement practice", icon="person-walking")
        header.addWidget(title)
        header.addStretch()
        body.addLayout(header)

        choices = QHBoxLayout()
        self.target_label = QLabel("Target reps")
        self.target = QSpinBox()
        self.target.setRange(1, 100)
        self.target.setMinimumHeight(36)
        self.target.setAccessibleName("Target reps")
        self.target_label.setBuddy(self.target)
        self.target.valueChanged.connect(self.update_count)
        choices.addWidget(self.target_label)
        choices.addWidget(self.target)
        choices.addStretch()
        body.addLayout(choices)
        self.reference = QLabel()
        self.reference.setTextFormat(Qt.TextFormat.PlainText)
        self.reference.setWordWrap(True)
        body.addWidget(self.reference)
        self.confirm = Button("Use this older demo as a squat")
        self.confirm.clicked.connect(self.prepare)
        body.addWidget(self.confirm)

        videos = QHBoxLayout()
        self.demo = RoutineDemo()
        self.camera_preview = CameraPreview()
        self.camera_preview.sample.connect(self.on_sample)
        self.camera_preview.unavailable.connect(self.unavailable)
        self.camera_preview.status.setWordWrap(True)
        videos.addWidget(self.camera_preview, 5)
        right = QVBoxLayout()
        right.addWidget(self.demo, 1)
        self.progress = RepetitionProgress()
        right.addWidget(self.progress, 1)
        legend = QLabel("Green: matched   ·   Amber: above limit\nBlue: comparing   ·   Gray: not evaluated")
        legend.setAlignment(Qt.AlignmentFlag.AlignCenter)
        legend.setWordWrap(True)
        right.addWidget(legend)
        videos.addLayout(right, 3)
        body.addLayout(videos, 1)
        self.feedback = QLabel()
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.feedback.setWordWrap(True)
        body.addWidget(self.feedback)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        body.addWidget(self.hint)
        controls = QHBoxLayout()
        back = BackButton()
        self.practice_back = back
        back.clicked.connect(self.clear_selection)
        controls.addWidget(back)
        controls.addStretch()
        self.end = Button("Finish early")
        self.end.clicked.connect(self.finish)
        controls.addWidget(self.end)
        self.toggle = Button()
        self.toggle.setObjectName("primaryButton")
        self.toggle.clicked.connect(self.toggle_counting)
        controls.addWidget(self.toggle)
        body.addLayout(controls)
        self.repetition_completed.connect(self.record)
        state.routines_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.items.blockSignals(True)
        self.items.clear()
        for routine in self.state.routines:
            item = QListWidgetItem(routine.name, self.items)
            item.setData(Qt.ItemDataRole.UserRole, routine.routine_id)
        self.items.blockSignals(False)
        self.clear_selection()

    def clear_selection(self):
        self.items.blockSignals(True)
        self.items.clearSelection()
        self.items.blockSignals(False)
        self.release_worker()
        self.tracker = None
        self.routine = None
        self.ready = False
        self.phase = "idle"
        self.camera_ready = False
        self.demo.select(None)
        self.stack.setCurrentWidget(self.selection)
        self.items.setEnabled(True)

    def release_worker(self):
        worker, self.worker = self.worker, None
        if worker:
            worker.shutdown()

    def select_routine(self, retry_target=None):
        selected = self.items.selectedItems()
        if not selected:
            return
        self.release_worker()
        self.tracker = None
        self.completed = 0
        self.assessments = {}
        self.phase = "idle"
        self.ready = False
        self.items.setEnabled(True)
        self.confirm.hide()
        self.feedback.clear()
        self.hint.setText("Keep your whole body in view. A 45° camera angle works best.")
        self.toggle.show()
        self.end.hide()
        routine_id = selected[0].data(Qt.ItemDataRole.UserRole) if selected else None
        self.routine = next((r for r in self.state.routines if r.routine_id == routine_id), None)
        self.demo.select(self.routine)
        self.target_label.setVisible(self.routine is not None)
        self.target.setVisible(self.routine is not None)
        self.target.setEnabled(True)
        if self.routine:
            # The saved value only seeds this session. Never edit the shared routine.
            self.target.setValue(self.routine.target_reps if retry_target is None else retry_target)
        self.progress.setVisible(self.routine is not None and self.routine.exercise != "other")
        self.update_count()
        if self.routine.exercise == "other":
            self.reference.setText("Playback only until you enable tracking for this older demo.")
            self.confirm.setText("Learn movement from this demo")
            self.confirm.show()
            self.toggle.hide()
        elif self.routine.exercise is None:
            self.confirm.setText("Use this older demo as a squat")
            self.reference.setText("This registration has no exercise type. Check the demo first.")
            self.confirm.show()
            self.toggle.hide()
        else:
            self.prepare()
        self.stack.setCurrentWidget(self.practice)
        self.update_button()

    def prepare(self):
        self.confirm.hide()
        self.progress.show()
        self.update_count()
        self.toggle.show()
        self.toggle.setText("Start practice")
        self.reference.setText("Preparing the reference movement…")
        self.worker = PracticeWorker(self.routine, self)
        self.worker.ready.connect(self.reference_ready)
        self.worker.failed.connect(self.reference_error)
        self.worker.scored.connect(self.scored)
        self.worker.start()

    def reference_ready(self):
        if not self.worker or self.sender() != self.worker:
            return
        self.reference.setText(self.routine.name)
        if self.worker.motion:
            motion = self.worker.motion
            names = ", ".join(JOINT_NAMES[j] for j in motion.joints)
            order = " · Either side first" if motion.mirror is not None else ""
            self.hint.setText(f"Tracking {names} · {len(motion.active)} key pose(s) per rep{order}")
        self.ready = True
        self.update_button()

    def reference_error(self, reason):
        if self.worker and self.sender() == self.worker:
            self.reference.setText(f"Cannot compare this demo: {reason} Choose another complete cycle.")
            self.ready = False
            self.update_button()

    def update_button(self):
        enabled = self.camera_ready and self.ready and self.phase in ("idle", "running", "paused")
        self.toggle.setEnabled(enabled)

    def update_count(self):
        if self.routine:
            target = self.target.value()
            self.progress.setRange(0, target)
            self.progress.setValue(self.completed)
            self.progress.set_assessments(self.assessments, self.routine.dtw_threshold)

    def toggle_counting(self):
        if self.phase == "running":
            self.tracker = None
            if self.routine:
                self.phase = "paused"
                self.toggle.setText("Resume")
                self.hint.setText("Paused. Resume from the starting pose.")
            else:
                self.phase = "idle"
                self.items.setEnabled(True)
                self.toggle.setText("Start again")
                self.hint.setText("Stopped. Starting again resets the count.")
            return
        if self.routine is None:
            self.completed = 0
            self.update_count()
        self.phase = "running"
        self.items.setEnabled(False)
        self.target.setEnabled(False)
        motion = self.worker.motion if self.worker else None
        self.tracker = MotionTracker(motion) if motion else SquatTracker()
        self.end.setVisible(self.routine is not None)
        self.toggle.setText("Pause" if self.routine else "Stop counting")
        self.hint.setText(self.tracker.hint if motion else "Stand still to set your starting position.")

    def on_sample(self, ms, result):
        if not self.camera_ready:
            self.camera_ready = True
            self.update_button()
        if self.tracker is None:
            return
        completed = self.tracker.append(ms, result)
        if isinstance(self.tracker, MotionTracker):
            self.hint.setText(self.tracker.hint)
        else:
            self.squat_hint(ms, self.tracker.detector)
        if completed:
            self.repetition_completed.emit(*completed)

    def squat_hint(self, ms, detector):
        if detector.last_valid != ms:
            self.hint.setText("Move into view so both hips are visible.")
        elif detector.standing_y is None:
            self.hint.setText("Stand still to set your starting position.")
        elif detector.reached_bottom:
            self.hint.setText("Return to standing to complete the rep.")
        else:
            self.hint.setText("Ready for a squat.")

    def record(self, rep, sequence):
        if self.phase != "running":
            return
        self.completed += 1
        self.update_count()
        if self.routine:
            self.feedback.setText(f"Comparing rep {self.completed}…")
            self.worker.submit(self.completed, sequence)
            if self.completed == self.target.value():
                self.finish()

    def scored(self, number, result):
        if not self.worker or self.sender() != self.worker:
            return
        self.assessments[number] = result
        self.progress.set_assessments(self.assessments, self.routine.dtw_threshold)
        if result.distance is None:
            self.feedback.setText(f"Rep {number} · Not evaluated: {result.reason}")
        else:
            label = "Matched" if result.matched(self.routine.dtw_threshold) else "Above limit"
            self.feedback.setText(f"Rep {number} · {label} · DTW {result.distance:.4f}")
        self.show_results_if_ready()

    def finish(self):
        self.phase = "finishing"
        self.tracker = None
        self.demo.player.stop()
        self.toggle.hide()
        self.end.hide()
        self.hint.setText("Finishing comparisons…")
        self.show_results_if_ready()

    def show_results_if_ready(self):
        if self.phase != "finishing" or len(self.assessments) != self.completed:
            return
        self.phase = "results"
        ordered = [self.assessments[i] for i in range(1, self.completed + 1)]
        self.results.display(self.routine, ordered, self.target.value())
        self.release_worker()
        self.camera_ready = False
        self.stack.setCurrentWidget(self.results)

    def unavailable(self):
        self.camera_ready = False
        self.tracker = None
        self.update_button()
        self.hint.setText("Camera or pose detection unavailable.")
        if self.routine and self.phase in ("running", "paused"):
            self.finish()
        elif self.phase == "running":
            self.phase = "idle"
            self.items.setEnabled(True)

    def hideEvent(self, event):
        self.camera_ready = False
        self.clear_selection()
        super().hideEvent(event)
