"""Free squat counting and routine-based practice with asynchronous DTW."""
from collections.abc import Callable
from time import perf_counter_ns

from PyQt6.QtCore import QSize, QThreadPool, Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QListWidgetItem,
    QSpinBox, QStackedWidget, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from core.timing import Measurement, measured, parameters, stage
from ui.button import BackButton, Button
from ui.clickable_list import ClickableList
from ui.line_chart import LineChart
from ui.page_title import PageTitle

from core.motion_tracker import MotionTracker
from core.score_history import ScoreHistory
from core.routine_validation import routine_problem
from core.squat import SquatDetector, SquatTracker
from models.app_state import AppState
from ui.camera_preview import CameraPreview
from ui.feet_visibility_warning import FeetVisibilityWarning
from ui.practice_worker import PracticeWorker
from ui.repetition_progress import PROGRESS_COLORS, RepetitionProgress
from ui.routine_demo import RoutineDemo
from ui.routine_thumbnails import ThumbnailTask, square_thumbnail
from ui.score_badge import ScoreBadge
from ui.routes import Page
from views.practice_results import PracticeResults
from views.practice_review import PracticeReview, ReviewClips
from views.reps_page import rep_clips


class RoutineItemDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.text = ""
        option.icon = QIcon()


class PatientPage(QWidget):
    repetition_completed = pyqtSignal(object, object)

    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.tracking_time = None
        self.state = state
        self.setObjectName("styledPage")
        self.worker = None
        self.routine = None
        self.camera_ready = False
        self.thumbnail_generation = 0
        self.thumbnail_tasks = {}
        self.stack = QStackedWidget()
        self.selection = QWidget()
        self.practice = QWidget()
        self.practice.setObjectName("squatPractice")
        self.results = PracticeResults()
        self.review = PracticeReview()
        self.recordings = ReviewClips()
        self.stack.addWidget(self.selection)
        self.stack.addWidget(self.practice)
        self.stack.addWidget(self.results)
        self.stack.addWidget(self.review)
        self.results.reviewRequested.connect(self.open_review)
        self.review.back.clicked.connect(self.close_review)
        self.results.choose.clicked.connect(self.clear_selection)
        self.results.home.clicked.connect(lambda: navigate(Page.HOME))
        self.results.retry.clicked.connect(lambda: self.select_routine(self.target.value()))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 24, 12)
        layout.addWidget(self.stack, 1)
        selection_layout = QVBoxLayout(self.selection)
        selection_layout.setContentsMargins(0, 0, 0, 0)
        selection_layout.addWidget(PageTitle("Movement practice", icon="person-walking"))
        self.items = ClickableList()
        self.items.setObjectName("patientRoutineList")
        self.items.setAccessibleName("Registered routines")
        self.items.setIconSize(QSize(72, 72))
        self.items.setItemDelegate(RoutineItemDelegate(self.items))
        self.items.itemSelectionChanged.connect(self.select_routine)
        selection_layout.addWidget(self.items, 1)
        selection_back = BackButton()
        self.selection_back = selection_back
        selection_back.clicked.connect(lambda: navigate(Page.HOME))
        selection_layout.addWidget(selection_back, alignment=Qt.AlignmentFlag.AlignLeft)
        body = QVBoxLayout(self.practice)
        body.setContentsMargins(0, 0, 0, 0)
        header = QHBoxLayout()
        title = PageTitle("Movement practice", icon="person-walking")
        header.addWidget(title)
        header.addStretch()
        body.addLayout(header)

        self.target = QSpinBox()
        self.target.setRange(1, 100)
        self.target.valueChanged.connect(self.target_changed)
        self.reference = QLabel()
        self.reference.setTextFormat(Qt.TextFormat.PlainText)
        self.reference.setWordWrap(True)
        body.addWidget(self.reference)

        videos = QHBoxLayout()
        self.demo = RoutineDemo()
        self.camera_preview = CameraPreview()
        self.camera_preview.live_frame.connect(self.capture_frame)
        self.camera_preview.sample.connect(self.on_sample)
        self.camera_preview.unavailable.connect(self.unavailable)
        self.camera_preview.status.setWordWrap(True)
        camera_column = QVBoxLayout()
        self.feet_warning = FeetVisibilityWarning()
        camera_column.addWidget(self.feet_warning)
        camera_column.addWidget(self.camera_preview, 1)
        videos.addLayout(camera_column, 5)
        right = QVBoxLayout()
        right.addWidget(self.demo, 1)
        self.progress = RepetitionProgress()
        self.progress.increase_requested.connect(self.target.stepUp)
        self.progress.decrease_requested.connect(self.target.stepDown)
        right.addWidget(self.progress, 1)
        legend = QGridLayout()
        legend.setHorizontalSpacing(12)
        legend.setVerticalSpacing(4)
        for index, (key, text) in enumerate((
            ("matched", "Matched"), ("above_limit", "Above limit"),
            ("comparing", "Comparing"), ("not_evaluated", "Not evaluated"),
        )):
            entry = QHBoxLayout()
            entry.setSpacing(6)
            swatch = QLabel()
            swatch.setFixedSize(16, 6)
            swatch.setStyleSheet(f"background-color: {PROGRESS_COLORS[key]}; border-radius: 3px;")
            entry.addWidget(swatch)
            entry.addWidget(QLabel(text))
            entry.addStretch()
            legend.addLayout(entry, index // 2, index % 2)
        right.addLayout(legend)
        videos.addLayout(right, 3)
        body.addLayout(videos, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        body.addWidget(self.hint)
        self.hint.hide()
        controls = QHBoxLayout()
        back = BackButton()
        self.practice_back = back
        back.clicked.connect(self.clear_selection)
        controls.addWidget(back)
        controls.addStretch()
        self.end = Button("Finish early")
        self.end.setObjectName("finishEarlyButton")
        self.end.set_icon("skip-forward")
        self.end.setEnabled(False)
        self.end.clicked.connect(self.finish)
        controls.addWidget(self.end)
        body.addLayout(controls)
        self.repetition_completed.connect(self.record)
        state.routines_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.thumbnail_generation += 1
        generation = self.thumbnail_generation
        thumbnails = []
        self.items.blockSignals(True)
        self.items.clear()
        for routine in self.state.routines:
            clips = rep_clips(routine, self.state.directory)
            if routine_problem(routine, clips):
                continue
            item = QListWidgetItem(routine.name, self.items)
            item.setData(Qt.ItemDataRole.UserRole, routine.routine_id)
            item.setSizeHint(QSize(0, 88))
            row = QWidget()
            row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 8, 12, 8)
            row_layout.setSpacing(10)
            row.thumbnail = QLabel()
            row.thumbnail.setFixedSize(72, 72)
            row_layout.addWidget(row.thumbnail)
            name = QLabel(routine.name)
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setWordWrap(True)
            row_layout.addWidget(name, 1)
            row.chart = LineChart(background=None, empty_text="", show_x_labels=False,
                                  show_y_labels=False, show_grid=False,
                                  compact=True, window=12, show_multiple_points=False,
                                  show_last_point=True)
            row.chart.setFixedSize(140, 54)
            policy = row.chart.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            row.chart.setSizePolicy(policy)
            row_layout.addWidget(row.chart)
            row.score_label = QLabel("Last\nscore")
            row.score_label.setObjectName("lastScoreLabel")
            row.score_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            policy = row.score_label.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            row.score_label.setSizePolicy(policy)
            row_layout.addWidget(row.score_label)
            row.score_badge = ScoreBadge()
            policy = row.score_badge.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            row.score_badge.setSizePolicy(policy)
            row_layout.addWidget(row.score_badge)
            self.items.setItemWidget(item, row)
            self.update_routine_chart(item)
            thumbnails.append((routine, clips))
        self.items.blockSignals(False)
        self.clear_selection()
        if thumbnails:
            task = ThumbnailTask(generation, thumbnails)
            self.thumbnail_tasks[generation] = task
            task.signals.ready.connect(self.thumbnail_ready)
            task.signals.finished.connect(self.thumbnail_finished)
            QThreadPool.globalInstance().start(task)

    def thumbnail_ready(self, generation, routine_id, image):
        if generation != self.thumbnail_generation:
            return
        for index in range(self.items.count()):
            item = self.items.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == routine_id:
                thumbnail = square_thumbnail(image)
                self.items.itemWidget(item).thumbnail.setPixmap(thumbnail)
                break

    def update_routine_chart(self, item, scores=None):
        if scores is None:
            scores = (ScoreHistory(self.state.directory, item.data(Qt.ItemDataRole.UserRole)).scores
                      if (self.state.directory / "scores.sqlite3").is_file() else [])
        row = self.items.itemWidget(item)
        chart = row.chart
        chart.set_values(scores[-chart.window:])
        chart.setVisible(bool(scores))
        row.score_badge.set_score(scores[-1] if scores else None)
        row.score_badge.setVisible(bool(scores))
        row.score_label.setVisible(bool(scores))

    def thumbnail_finished(self, generation):
        self.thumbnail_tasks.pop(generation, None)

    def clear_selection(self):
        self.review.clear()
        self.recordings = ReviewClips()
        self.items.blockSignals(True)
        self.items.clearSelection()
        self.items.setCurrentRow(-1)
        self.items.blockSignals(False)
        self.release_worker()
        self.stop_timing("interrupted")
        self.tracker = None
        self.routine = None
        self.ready = False
        self.phase = "idle"
        self.camera_ready = False
        self.feet_warning.reset()
        self.demo.select(None)
        self.stack.setCurrentWidget(self.selection)
        self.items.setEnabled(True)
        self.selection_back.setFocus()

    def release_worker(self):
        worker, self.worker = self.worker, None
        if worker:
            worker.shutdown()

    def select_routine(self, retry_target=None):
        selected = self.items.selectedItems()
        if not selected:
            return
        self.recordings = ReviewClips()
        self.release_worker()
        self.stop_timing("interrupted")
        self.tracker = None
        self.completed = 0
        self.end.setEnabled(False)
        self.assessments = {}
        self.phase = "idle"
        self.ready = False
        self.items.setEnabled(True)
        self.hint.setText("Keep your whole body in view. A 45° camera angle works best.")
        self.end.hide()
        routine_id = selected[0].data(Qt.ItemDataRole.UserRole) if selected else None
        self.routine = next((r for r in self.state.routines if r.routine_id == routine_id), None)
        self.demo.select(self.routine)
        self.target.setEnabled(True)
        if self.routine:
            # The saved value only seeds this session. Never edit the shared routine.
            self.history = ScoreHistory(self.state.directory, routine_id)
            self.target.setValue(self.routine.target_reps if retry_target is None else retry_target)
        self.progress.setVisible(self.routine is not None and self.routine.exercise != "other")
        self.update_count()
        self.prepare()
        self.stack.setCurrentWidget(self.practice)
        self.start_if_ready()

    def prepare(self):
        self.progress.show()
        self.update_count()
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
        self.hint.setText("Follow the demo and keep your whole body in view.")
        self.ready = True
        self.start_if_ready()

    def reference_error(self, reason):
        if self.worker and self.sender() == self.worker:
            self.reference.setText(f"Cannot compare this demo: {reason} Choose another complete cycle.")
            self.ready = False
            self.start_if_ready()

    def start_if_ready(self):
        if self.camera_ready and self.ready and self.phase == "idle" and self.routine:
            self.phase = "running"
            motion = self.worker.motion if self.worker else None
            self.tracker = MotionTracker(motion) if motion else SquatTracker()
            self.tracking_time = Measurement("practice", exercise=self.routine.exercise)
            self.end.show()
            self.hint.setText(self.tracker.hint if motion else "Stand still to set your starting position.")

    def update_count(self):
        if self.routine:
            target = self.target.value()
            self.progress.setRange(0, target)
            self.progress.setValue(self.completed)
            self.progress.set_assessments(self.assessments, self.routine.dtw_threshold)
            self.progress.increase.setEnabled(target < self.target.maximum())
            self.progress.decrease.setEnabled(target > max(self.target.minimum(), self.completed + 1))

    def target_changed(self):
        self.update_count()
        if self.phase == "running" and self.completed and self.completed >= self.target.value():
            self.finish()

    def capture_frame(self, ms, rgb):
        if self.phase == "running" and self.tracker is not None:
            window = getattr(self.tracker, "max_ms", SquatDetector.MAX_REP_MS)
            with stage("review_capture", self.tracking_time):
                self.recordings.capture(ms, rgb, window)

    def on_sample(self, ms, result):
        self.feet_warning.on_sample(ms, result)
        if not self.camera_ready:
            self.camera_ready = True
            self.start_if_ready()
        if self.tracker is None:
            return
        with stage("track", self.tracking_time):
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
        self.end.setEnabled(True)
        with stage("review_clip", self.tracking_time):
            self.recordings.complete(self.completed, rep)
        self.update_count()
        if self.routine:
            self.worker.submit(self.completed, sequence)
            if self.completed == self.target.value():
                self.finish()

    def scored(self, number, result):
        if not self.worker or self.sender() != self.worker:
            return
        self.assessments[number] = result
        self.progress.set_assessments(self.assessments, self.routine.dtw_threshold)
        threshold = self.routine.dtw_threshold
        if result.distance is None or result.matched(threshold):
            self.recordings.clips.pop(number, None)
        self.show_results_if_ready()

    def stop_timing(self, status):
        if self.tracking_time is not None:
            self.tracking_time.parameters.update(repetitions=self.completed, target=self.target.value())
            self.tracking_time.finish(status)
            self.tracking_time = None

    def finish(self):
        self.stop_timing("ok")
        self.recordings.recent.clear()
        self.phase = "finishing"
        self.tracker = None
        self.demo.player.stop()
        self.end.hide()
        self.hint.setText("Finishing comparisons…")
        self.wait_start = perf_counter_ns()
        self.show_results_if_ready()

    def show_results_if_ready(self):
        if self.phase != "finishing" or len(self.assessments) != self.completed:
            return
        self.phase = "results"
        self.present_results((perf_counter_ns() - self.wait_start) / 1e6)

    @measured("practice_results")
    def present_results(self, wait_ms):
        parameters(assessment_wait_ms=wait_ms, repetitions=self.completed, target=self.target.value(),
                   review_clips=len(self.recordings.clips), history_entries=len(self.history.scores))
        ordered = [self.assessments[i] for i in range(1, self.completed + 1)]
        with stage("record_session"):
            self.history.record_session(
                (a.score(self.routine.dtw_threshold) for a in ordered),
                assessments=ordered, target_reps=self.target.value(), threshold=self.routine.dtw_threshold,
            )
        parameters(history_available=self.history.available)
        for index in range(self.items.count()):
            item = self.items.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == self.routine.routine_id:
                with stage("update_chart"):
                    self.update_routine_chart(item, self.history.scores)
                break
        with stage("prepare_display"):
            self.results.display(self.routine, ordered, self.target.value(), self.history, self.recordings.clips)
        self.release_worker()
        self.camera_ready = False
        with stage("switch_page"):
            self.stack.setCurrentWidget(self.results)

    def open_review(self, number=-1):
        self.review.display(self.routine, self.recordings.clips, selected=number)
        self.stack.setCurrentWidget(self.review)

    def close_review(self):
        self.review.clear()
        self.stack.setCurrentWidget(self.results)

    def unavailable(self):
        self.stop_timing("unavailable")
        self.camera_ready = False
        self.feet_warning.reset()
        self.tracker = None
        self.start_if_ready()
        self.hint.setText("Camera or pose detection unavailable.")
        if self.routine and self.phase == "running":
            self.finish()
        elif self.phase == "running":
            self.phase = "idle"
            self.items.setEnabled(True)

    def hideEvent(self, event):
        self.camera_ready = False
        self.clear_selection()
        super().hideEvent(event)
