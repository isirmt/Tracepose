import logging
import shutil
from core.timing import Measurement, measured, parameters, stage
from pathlib import Path

from PyQt6.QtCore import QProcess, QSize, QThread, QThreadPool, QTimer, Qt, QUrl
from PyQt6.QtGui import QIcon
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget,
)

from ui.button import BackButton, Button
from ui.clip_timeline import ClipTimeline, FrameTask
from ui.feet_timeline import VisibilityTask
from ui.video_preview import VideoPreview
from ui.save_progress import SaveProgress
from ui.routine_banner import RoutineBanner

from core.clip import export_clip
from core.motion_profile import extract_motion_profile
from core.pose_sequence import PoseSequence, extract_sequence
from core.rep_average import average_reps
from core.rep_report import save_report
from ui.routes import Page


class TemplateWorker(QThread):
    """Analyze only the exported interval, outside the Qt event loop."""

    def __init__(self, path, parent):
        super().__init__(parent)
        self.path = path
        self.template = None

    @measured("create_template")
    def run(self):
        try:
            sequence = extract_sequence(self.path)
            if sequence.valid.any() or sequence.local_vectors is not None:
                try:
                    sequence.metadata["motion_profile"] = extract_motion_profile(sequence)
                except Exception:
                    logging.exception("Could not profile motion. Keeping the original skeleton.")
                with stage("serialize"):
                    self.template = sequence.to_bytes()
        except Exception:
            logging.exception("Could not extract skeleton. Saving video only.")
        finally:
            parameters(template_created=self.template is not None)


class ClippingPage(QWidget):
    def __init__(self, state, navigate):
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        self.navigate = navigate
        self.export_time = None
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.output = None
        self.reps = []  # (start_ms, end_ms) of each marked repetition
        self.saved = 0  # how many of them are already saved
        self.clips, self.folder = [], None
        self.frame_generation = 0
        self.frame_tasks = {}
        self.visibility_generation = 0
        self.visibility_tasks = {}
        self.saving = False
        self.player = QMediaPlayer(self)
        self.video = VideoPreview()
        self.rep_badge = QLabel("Rep #1", self.video)
        self.rep_badge.setObjectName("repBadge")
        self.rep_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.rep_badge.move(12, 12)
        self.rep_badge.raise_()
        self.feet_badge = QWidget(self.video)
        self.feet_badge.setObjectName("missingFeetBadge")
        self.feet_badge.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.feet_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.feet_badge.setFixedHeight(36)
        badge_layout = QHBoxLayout(self.feet_badge)
        badge_layout.setContentsMargins(12, 4, 12, 4)
        badge_layout.setSpacing(6)
        feet_icon = QLabel()
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "user-exclamation-point.svg"
        feet_icon.setPixmap(QIcon(str(icon_path)).pixmap(20, 20))
        badge_layout.addWidget(feet_icon)
        badge_text = QLabel("Feet not found")
        badge_text.setObjectName("missingFeetBadgeText")
        badge_layout.addWidget(badge_text)
        overlay = QVBoxLayout(self.video)
        overlay.setContentsMargins(12, 12, 12, 12)
        overlay.addWidget(self.feet_badge, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        overlay.addStretch()
        self.feet_badge.hide()
        self.player.setVideoSink(self.video.sink)
        self.player.durationChanged.connect(self.loaded)
        self.player.positionChanged.connect(self.check_end)
        self.player.positionChanged.connect(self.update_feet_badge)
        self.player.errorOccurred.connect(self.media_error)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.title = RoutineBanner()
        outer.addWidget(self.title)
        layout = QVBoxLayout()
        layout.setContentsMargins(12, 9, 9, 12)
        outer.addLayout(layout, 1)
        layout.addWidget(self.video, 1)
        self.start = QSlider(Qt.Orientation.Horizontal, self)
        self.end = QSlider(Qt.Orientation.Horizontal, self)
        for slider in (self.start, self.end):
            slider.hide()
            slider.valueChanged.connect(self.adjust)
        self.timeline = ClipTimeline()
        self.timeline.setToolTip("Drag the handles to select a range. Yellow marks frames where a foot was not detected.")
        self.timeline.rangeChanged.connect(self.set_timeline_range)
        self.timeline.seekRequested.connect(self.seek_timeline)
        self.player.positionChanged.connect(self.timeline.set_position)
        layout.addWidget(self.timeline)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        layout.addWidget(self.message)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.back = BackButton("Retake")
        self.back.clicked.connect(self.retake)
        self.preview = Button("Play selection")
        self.preview.set_icon("play")
        self.preview.clicked.connect(self.play)
        self.undo = Button()
        self.undo.setObjectName("undoRepButton")
        self.undo.set_icon("undo-2")
        self.undo.setFixedSize(44, 44)
        self.undo.setAccessibleName("Undo the last marked repetition")
        self.undo.setToolTip("Undo the last marked repetition")
        self.undo.setEnabled(False)
        self.undo.clicked.connect(self.undo_rep)
        self.next = Button("Mark as Rep")
        self.next.setObjectName("markRepButton")
        self.next.clicked.connect(self.next_rep)
        self.update_mark_appearance()
        self.save = Button("Finish")
        self.save.setObjectName("primaryButton")
        self.save.set_icon("save-white")
        icon = self.save.icon()
        disabled_icon = Path(__file__).resolve().parent.parent / "assets" / "icons" / "save.svg"
        icon.addFile(str(disabled_icon), QSize(), QIcon.Mode.Disabled)
        self.save.setIcon(icon)
        self.save.clicked.connect(self.submit)
        buttons.addWidget(self.back)
        buttons.addWidget(self.preview)
        buttons.addStretch()
        buttons.addWidget(self.undo)
        buttons.addWidget(self.next)
        buttons.addWidget(self.save)
        layout.addLayout(buttons)
        self.save_progress = SaveProgress(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "save_progress"):
            self.save_progress.setGeometry(self.rect())

    def showEvent(self, event):
        super().showEvent(event)
        draft = self.state.registration
        self.title.setText(draft.name)
        self.back.setText("Back" if draft.from_file else "Retake")
        self.video.set_times(0, 0)
        self.reps, self.saved = [], 0
        self.rep_badge.setText("Rep #1")
        self.rep_badge.adjustSize()
        self.clips, self.folder = [], None  # exported repetitions, kept for averaging
        self.frame_generation += 1
        self.timeline.frames = []
        self.timeline.set_missing_feet([])
        self.feet_badge.hide()
        self.timeline.set_duration(0)
        self.timeline.set_range(0, 0)
        task = FrameTask(self.frame_generation, draft.recording)
        self.frame_tasks[self.frame_generation] = task
        task.signals.ready.connect(self.frames_ready)
        QThreadPool.globalInstance().start(task)
        self.visibility_generation += 1
        visibility = VisibilityTask(self.visibility_generation, draft.recording)
        self.visibility_tasks[self.visibility_generation] = visibility
        visibility.signals.updated.connect(self.visibility_updated)
        visibility.signals.finished.connect(self.visibility_finished)
        self.timeline.setAccessibleDescription("Foot visibility is being analyzed.")
        self.timeline.setToolTip("Analyzing foot visibility. Yellow marks frames where a foot was not detected.")
        QThreadPool.globalInstance().start(visibility)
        self.message.clear()
        self.message.hide()
        self.controls(False)
        self.player.setSource(QUrl.fromLocalFile(str(draft.recording)))
        self.player.pause()

    def controls(self, enabled):
        for widget in (self.start, self.end, self.save, self.preview, self.next):
            widget.setEnabled(enabled)
        self.timeline.setEnabled(enabled)
        self.save.setEnabled(enabled and bool(self.reps))
        self.undo.setEnabled(enabled and bool(self.reps))
        self.back.setEnabled(self.output is None)
        self.update_mark_appearance()

    def media_error(self, error, message):
        self.message.setText(f"Cannot preview recording: {message}")
        self.message.show()
        self.controls(False)

    def loaded(self, duration):
        if duration <= 0 or self.output:
            return
        for slider, value in [(self.start, 0), (self.end, duration)]:
            slider.blockSignals(True)
            slider.setRange(0, duration)
            slider.setValue(value)
            slider.blockSignals(False)
        self.timeline.set_duration(duration)
        self.message.clear()
        self.message.hide()
        self.controls(True)
        self.adjust()

    def adjust(self):
        self.player.pause()
        draft = self.state.registration
        draft.start_ms, draft.end_ms = self.start.value(), self.end.value()
        valid = draft.start_ms < draft.end_ms
        self.timeline.set_range(draft.start_ms, draft.end_ms)
        self.save.setEnabled(bool(self.reps))
        self.next.setEnabled(valid)
        self.update_mark_appearance()
        self.preview.setEnabled(valid)
        self.video.set_times(draft.start_ms, draft.end_ms)
        self.rep_badge.setText(f"Rep #{len(self.reps) + 1}")
        self.rep_badge.adjustSize()
        self.message.setText("" if valid else "End must be after start.")
        self.message.setVisible(not valid)
        self.player.setPosition(draft.end_ms if self.sender() is self.end else draft.start_ms)

    def next_rep(self):
        end = self.end.value()
        self.reps.append((self.start.value(), end))
        self.start.setValue(end)  # the next rep usually begins where this one ended
        self.end.setValue(self.end.maximum())
        self.adjust()
        self.next.setEnabled(False)
        self.update_mark_appearance()
        self.save.setEnabled(True)
        self.undo.setEnabled(True)
        self.message.clear()
        self.message.hide()

    def undo_rep(self):
        if not self.reps or self.saving:
            return
        if self.saved == len(self.reps):
            clip = self.clips[-1]
            try:
                clip.with_suffix(".template").unlink(missing_ok=True)
                clip.unlink(missing_ok=True)
            except OSError as error:
                self.message.setText(f"Could not undo rep: {error}")
                self.message.show()
                return
            self.clips.pop()
            self.saved -= 1
        start, end = self.reps.pop()
        for slider, value in ((self.start, start), (self.end, end)):
            slider.blockSignals(True)
            slider.setValue(value)
            slider.blockSignals(False)
        self.undo.setEnabled(bool(self.reps))
        self.adjust()

    def play(self):
        self.player.setPosition(self.start.value())
        self.player.play()

    def set_timeline_range(self, start, end):
        self.start.setValue(start)
        self.end.setValue(end)

    def seek_timeline(self, position):
        self.player.pause()
        self.player.setPosition(position)

    def frames_ready(self, generation, images):
        self.frame_tasks.pop(generation, None)
        if generation == self.frame_generation:
            self.timeline.frames = images
            self.timeline.update()

    def visibility_updated(self, generation, intervals):
        if generation == self.visibility_generation:
            self.timeline.set_missing_feet(intervals)
            self.update_feet_badge(self.player.position())

    def update_feet_badge(self, position):
        self.feet_badge.setVisible(any(start <= position < end
                                      for start, end in self.timeline.missing_feet))

    def visibility_finished(self, generation, completed):
        self.visibility_tasks.pop(generation, None)
        if generation == self.visibility_generation:
            message = ("Yellow marks frames where one or both feet were not detected." if completed
                       else "Foot visibility analysis could not be completed.")
            self.timeline.setAccessibleDescription(message)
            self.timeline.setToolTip(message)

    def check_end(self, position):
        if position >= self.end.value() and self.player.isPlaying():
            self.player.pause()

    def retake(self):
        if not self.state.registration.from_file:
            self.state.registration.recording = None
        self.navigate(Page.ROUTINE_NAME)

    def hideEvent(self, event):
        self.frame_generation += 1
        self.visibility_generation += 1
        for task in self.visibility_tasks.values():
            task.cancel()
        for task in self.visibility_tasks.values():
            task.done.wait(5)
        # Leaving without a published routine (Back/Retake): remove its rep clips.
        if self.folder and self.output is None and not self.final.with_suffix(".json").exists():
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder, self.clips, self.reps, self.saved = None, [], [], 0
        self.player.stop()
        self.player.setSource(QUrl())
        self.video.clear()
        super().hideEvent(event)

    def update_mark_appearance(self):
        needs_rep = not self.reps
        if self.next.property("needsRep") == needs_rep:
            return
        self.next.setProperty("needsRep", needs_rep)
        self.next.set_icon("flag-triangle-right-amber" if needs_rep else "flag-triangle-right")
        self.next.style().unpolish(self.next)
        self.next.style().polish(self.next)
        self.next.update()

    def submit(self):
        if not self.reps or self.saving:
            return
        self.saving = True
        self.message.clear()
        self.message.hide()
        self.save_progress.begin(len(self.reps))
        self.export_next()

    def export_next(self):
        self.player.pause()
        if self.saved == len(self.reps):
            self.save_progress.step(self.saved * 2, "Combining repetitions and saving the routine…")
            QTimer.singleShot(0, self.combine)
            return
        draft = self.state.registration
        draft.start_ms, draft.end_ms = self.reps[self.saved]
        try:
            if self.folder is None:  # reps/<routine ID>, so deleting the routine finds it
                self.final = self.state.new_clip_path()
                self.folder = self.state.directory / "reps" / self.final.stem.removeprefix("routine-")
            self.folder.mkdir(parents=True, exist_ok=True)
            self.output = self.folder / f"rep{self.saved + 1}.mp4"
            self.controls(False)
            self.save_progress.step(self.saved * 2, f"Saving rep {self.saved + 1} of {len(self.reps)}…")
            self.export_time = Measurement("export_clip", duration_ms=draft.end_ms - draft.start_ms,
                                           repetition=self.saved + 1)
            export_clip(self.process, self.state.registration, self.output)
        except (OSError, RuntimeError) as error:
            self.fail(str(error))

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.fail(self.process.errorString())

    def finished(self, code, status):
        if code or status != QProcess.ExitStatus.NormalExit:
            self.fail(bytes(self.process.readAllStandardError()).decode(errors="replace") or "Export failed")
            return
        if self.export_time is not None:
            self.export_time.finish()
            self.export_time = None
        self.save_progress.step(self.saved * 2 + 1, f"Analyzing rep {self.saved + 1} of {len(self.reps)}…")
        self.worker = TemplateWorker(self.output, self)
        self.worker.finished.connect(self.publish)
        self.worker.start()

    def publish(self):
        template = self.worker.template
        self.worker.deleteLater()
        self.worker = None
        try:
            if template is not None:
                self.output.with_suffix(".template").write_bytes(template)
        except OSError as error:
            self.fail(str(error))
            return
        self.clips.append(self.output)
        self.output = None
        self.saved += 1
        self.export_next()

    @measured("combine_templates")
    def combine(self):
        """Publish one routine: the averaged motion and the closest repetition's video."""
        try:
            found = [c for c in self.clips if c.with_suffix(".template").is_file()]
            parameters(clips=len(self.clips), templates=len(found), published=False)
            video, template = (found or self.clips)[0], None
            if len(found) > 1:
                template, closest = average_reps(
                    [PoseSequence.load(c.with_suffix(".template")) for c in found])
                video = found[closest]
            elif found:
                template = video.with_suffix(".template").read_bytes()
            self.output = self.final
            with stage("copy_video"):
                shutil.copyfile(video, self.output)
            name = self.state.registration.name  # publish() clears the draft
            with stage("publish"):
                self.state.publish(self.output, template)
            parameters(published=True)
        except (OSError, ValueError) as error:
            self.fail(str(error))
            return
        if template is not None:
            try:
                with stage("save_report"):
                    save_report(self.state.directory, self.output.stem.removeprefix("routine-"),
                                name, template, [c.with_suffix(".template") for c in found])
            except Exception:
                logging.exception("Could not save the CSV report. The routine is saved.")
        self.output = None
        self.save_progress.progress.setValue(self.save_progress.progress.maximum())
        self.save_progress.hide()
        self.saving = False
        self.navigate(Page.DOCTOR)

    def fail(self, message):
        if self.export_time is not None:
            self.export_time.finish("failed")
            self.export_time = None
        if self.output:
            try:
                self.output.unlink(missing_ok=True)
            except OSError as error:
                message += f" {error}"
        self.output = None
        self.saving = False
        self.save_progress.hide()
        self.controls(True)
        self.message.setText(f"Save failed: {message}")
        self.message.show()
