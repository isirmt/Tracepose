"""Record only while the recording page is active."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtMultimedia import (
    QCamera, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder,
)
from ui.pose_preview import LivePreview
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.button import BackButton, Button
from ui.feet_visibility_warning import FeetVisibilityWarning

from ui.routes import Page


class RegisterCameraPage(QWidget):
    def __init__(self, state, navigate):
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        self.navigate = navigate
        self.camera = None
        self.temp = None
        self.capture_session = QMediaCaptureSession(self)
        self.video = LivePreview()
        self.feet_warning = FeetVisibilityWarning()
        self.capture_session.setVideoSink(self.video.sink)
        self.recorder = QMediaRecorder(self)
        self.capture_session.setRecorder(self.recorder)
        media_format = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
        media_format.setVideoCodec(QMediaFormat.VideoCodec.H264)
        self.recorder.setMediaFormat(media_format)
        # PyQt 6.12.1 cannot connect recorderStateChanged on Windows.
        self.monitor = QTimer(self)
        self.monitor.setInterval(100)
        self.monitor.timeout.connect(self.poll)
        self.recorder.errorChanged.connect(self.check_error)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.stop = Button("Stop Record")
        self.stop.setObjectName("primaryButton")
        self.stop.clicked.connect(lambda: self.finish(Page.CLIPPING))
        self.back = BackButton()
        self.back.clicked.connect(lambda: self.finish(Page.ROUTINE_NAME))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 9, 12)
        layout.addWidget(self.title)
        layout.addWidget(self.feet_warning)
        layout.addWidget(self.video, 1)
        layout.addWidget(self.message)
        buttons = QHBoxLayout()
        buttons.addWidget(self.back)
        buttons.addStretch()
        buttons.addWidget(self.stop)
        layout.addLayout(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        self.feet_warning.reset()
        self.target = None
        self.stop.setEnabled(False)
        self.back.setEnabled(True)
        self.title.setText(self.state.registration.name)
        self.message.setText("Starting camera…")
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            self.message.setText("No camera found. Connect a camera and go back to retry.")
            return
        try:
            self.temp = TemporaryDirectory(ignore_cleanup_errors=True)
        except OSError as error:
            self.message.setText(str(error))
            return
        output = Path(self.temp.name) / "recording.mp4"
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(output)))
        self.camera = QCamera(device, self)
        self.camera.errorOccurred.connect(self.failed)
        self.camera.activeChanged.connect(self.on_active)
        self.capture_session.setCamera(self.camera)
        self.video.start()
        self.video.worker.sample.connect(self.on_pose_sample)
        self.camera.start()

    def on_pose_sample(self, timestamp, result):
        if self.video.worker and self.sender() == self.video.worker and self.isVisible():
            self.feet_warning.on_sample(timestamp, result)

    def on_active(self, active):
        if active and self.camera and self.target is None:
            self.monitor.start()
            self.recorder.record()

    def check_error(self):
        if self.recorder.error() != QMediaRecorder.Error.NoError:
            self.failed(None, self.recorder.errorString())

    def poll(self):
        status = self.recorder.recorderState()
        if self.target is None and status == QMediaRecorder.RecorderState.StoppedState:
            self.failed(None, self.recorder.errorString() or "Recording stopped unexpectedly")
        else:
            self.on_status(status)

    def failed(self, error, message):
        self.feet_warning.reset()
        self.monitor.stop()
        self.target = None
        self.message.setText(f"Recording failed: {message}. Go back to retry.")
        self.stop.setEnabled(False)
        self.back.setEnabled(True)
        self.recorder.stop()
        if self.camera:
            self.camera.stop()

    def finish(self, target):
        self.target = target
        self.stop.setEnabled(False)
        self.back.setEnabled(False)
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.StoppedState:
            self.on_status(self.recorder.recorderState())
        else:
            self.recorder.stop()

    def on_status(self, status):
        if status == QMediaRecorder.RecorderState.RecordingState and self.target is None:
            self.message.setText("● Recording")
            self.stop.setEnabled(True)
        elif status == QMediaRecorder.RecorderState.StoppedState and self.target:
            target, self.target = self.target, None
            if target == Page.CLIPPING:
                path = Path(self.recorder.actualLocation().toLocalFile())
                if not path.is_file():
                    self.failed(None, "No video was created")
                    return
                self.state.registration.recording = path
                self.state.registration.live_counts = self.video.counts()
            self.navigate(target)

    def clear_recording(self):
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def hideEvent(self, event):
        self.feet_warning.reset()
        self.monitor.stop()
        self.target = None
        self.recorder.stop()
        if self.camera:
            self.camera.stop()
            self.capture_session.setCamera(None)
            self.camera.deleteLater()
            self.camera = None
        self.video.shutdown()
        super().hideEvent(event)
