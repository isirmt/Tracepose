import logging

from PyQt6.QtCore import QProcess, QThread, Qt, QUrl
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from core.clip import export_clip
from core.pose_sequence import extract_sequence
from ui.routes import Page


class TemplateWorker(QThread):
    """Analyze only the exported interval, outside the Qt event loop."""

    def __init__(self, path, parent):
        super().__init__(parent)
        self.path = path
        self.template = None

    def run(self):
        try:
            sequence = extract_sequence(self.path)
            if sequence.valid.any():
                self.template = sequence.to_bytes()
        except Exception:
            logging.exception("Could not extract skeleton. Saving video only.")


class ClippingPage(QWidget):
    def __init__(self, state, navigate):
        super().__init__()
        self.state = state
        self.navigate = navigate
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.output = None
        self.player = QMediaPlayer(self)
        video = QVideoWidget()
        self.player.setVideoOutput(video)
        self.player.durationChanged.connect(self.loaded)
        self.player.positionChanged.connect(self.check_end)
        self.player.errorOccurred.connect(self.media_error)
        layout = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(video, 1)
        self.times = QLabel()
        layout.addWidget(self.times)
        self.start = QSlider(Qt.Orientation.Horizontal)
        self.end = QSlider(Qt.Orientation.Horizontal)
        for label, slider in [("Start", self.start), ("End", self.end)]:
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(slider)
            layout.addLayout(row)
            slider.valueChanged.connect(self.adjust)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QHBoxLayout()
        self.back = QPushButton("Retake")
        self.back.clicked.connect(self.retake)
        self.preview = QPushButton("Play selection")
        self.preview.clicked.connect(self.play)
        self.save = QPushButton("Save")
        self.save.clicked.connect(self.submit)
        buttons.addWidget(self.back)
        buttons.addWidget(self.preview)
        buttons.addStretch()
        buttons.addWidget(self.save)
        layout.addLayout(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        draft = self.state.registration
        self.title.setText(draft.name)
        self.times.clear()
        self.message.setText("Loading recording…")
        self.controls(False)
        self.player.setSource(QUrl.fromLocalFile(str(draft.recording)))
        self.player.pause()

    def controls(self, enabled):
        for widget in (self.start, self.end, self.save, self.preview):
            widget.setEnabled(enabled)
        self.back.setEnabled(self.output is None)

    def media_error(self, error, message):
        self.message.setText(f"Cannot preview recording: {message}")
        self.controls(False)

    def loaded(self, duration):
        if duration <= 0 or self.output:
            return
        for slider, value in [(self.start, 0), (self.end, duration)]:
            slider.blockSignals(True)
            slider.setRange(0, duration)
            slider.setValue(value)
            slider.blockSignals(False)
        self.message.clear()
        self.controls(True)
        self.adjust()

    def adjust(self):
        self.player.pause()
        draft = self.state.registration
        draft.start_ms, draft.end_ms = self.start.value(), self.end.value()
        valid = draft.start_ms < draft.end_ms
        self.save.setEnabled(valid)
        self.preview.setEnabled(valid)
        self.times.setText(f"Start {draft.start_ms / 1000:.3f} s    End {draft.end_ms / 1000:.3f} s")
        self.message.setText("" if valid else "End must be after start.")
        self.player.setPosition(draft.end_ms if self.sender() is self.end else draft.start_ms)

    def play(self):
        self.player.setPosition(self.start.value())
        self.player.play()

    def check_end(self, position):
        if position >= self.end.value() and self.player.isPlaying():
            self.player.pause()

    def retake(self):
        self.state.registration.recording = None
        self.navigate(Page.ROUTINE_NAME)

    def hideEvent(self, event):
        self.player.stop()
        self.player.setSource(QUrl())
        super().hideEvent(event)

    def submit(self):
        self.player.pause()
        try:
            self.output = self.state.new_clip_path()
            self.controls(False)
            self.message.setText("Saving…")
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
        self.message.setText("Extracting 3D skeleton from selection...")
        self.worker = TemplateWorker(self.output, self)
        self.worker.finished.connect(self.publish)
        self.worker.start()

    def publish(self):
        template = self.worker.template
        self.worker.deleteLater()
        self.worker = None
        try:
            self.state.publish(self.output, template)
        except (OSError, ValueError) as error:
            self.fail(str(error))
            return
        self.output = None
        self.navigate(Page.DOCTOR)

    def fail(self, message):
        if self.output:
            try:
                self.output.unlink(missing_ok=True)
            except OSError as error:
                message += f" {error}"
        self.output = None
        self.controls(True)
        self.message.setText(f"Save failed: {message}")
