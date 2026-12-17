"""Record only while the recording page is active."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt6.QtCore import QAbstractAnimation, QPropertyAnimation, Qt, QTimer, QUrl
from PyQt6.QtGui import QIcon
from PyQt6.QtMultimedia import (
    QCamera, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder,
)
from ui.pose_preview import LivePreview
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.button import BackButton, Button
from ui.feet_visibility_warning import FeetVisibilityWarning
from ui.routine_banner import RoutineBanner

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
        self.video.layout().setContentsMargins(0, 0, 0, 0)
        self.video.layout().setSpacing(0)
        self.video.picture.setObjectName("recordingPreview")
        self.video.status.hide()
        self.recording_badge = QWidget(self.video.picture)
        self.recording_badge.setObjectName("recordingBadge")
        self.recording_badge.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.recording_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        badge_layout = QHBoxLayout(self.recording_badge)
        badge_layout.setContentsMargins(12, 6, 12, 6)
        badge_layout.setSpacing(6)
        self.recording_icon = QLabel()
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "video.svg"
        self.recording_icon.setPixmap(QIcon(str(icon_path)).pixmap(18, 18))
        badge_layout.addWidget(self.recording_icon)
        self.recording_text = QLabel("REC")
        self.recording_text.setObjectName("recordingBadgeText")
        badge_layout.addWidget(self.recording_text)
        opacity = QGraphicsOpacityEffect(self.recording_badge)
        self.recording_badge.setGraphicsEffect(opacity)
        self.recording_pulse = QPropertyAnimation(opacity, b"opacity", self)
        self.recording_pulse.setDuration(2000)
        self.recording_pulse.setStartValue(1.0)
        self.recording_pulse.setKeyValueAt(0.5, 0.55)
        self.recording_pulse.setEndValue(1.0)
        self.recording_pulse.setLoopCount(-1)
        self.recording_badge.move(12, 12)
        self.hide_recording_badge()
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
        self.title = RoutineBanner()
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        self.stop = Button("Stop Record")
        self.stop.setObjectName("primaryButton")
        self.stop.set_icon("square")
        self.stop.clicked.connect(lambda: self.finish(Page.CLIPPING))
        self.back = BackButton()
        self.back.clicked.connect(lambda: self.finish(Page.ROUTINE_NAME))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.title)
        layout = QVBoxLayout()
        layout.setContentsMargins(12, 9, 9, 12)
        outer.addLayout(layout, 1)
        layout.addWidget(self.feet_warning)
        layout.addWidget(self.video, 1)
        layout.addWidget(self.message)
        layout.addSpacing(12)
        buttons = QHBoxLayout()
        buttons.addWidget(self.back)
        buttons.addStretch()
        buttons.addWidget(self.stop)
        layout.addLayout(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        self.feet_warning.reset()
        self.hide_recording_badge()
        self.pose_error = None
        self.target = None
        self.stop.setEnabled(False)
        self.back.setEnabled(True)
        self.title.setText(self.state.registration.name)
        self.message.clear()
        self.message.hide()
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            self.message.setText("No camera found. Connect a camera and go back to retry.")
            self.message.show()
            return
        try:
            self.temp = TemporaryDirectory(ignore_cleanup_errors=True)
        except OSError as error:
            self.message.setText(str(error))
            self.message.show()
            return
        output = Path(self.temp.name) / "recording.mp4"
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(output)))
        self.camera = QCamera(device, self)
        self.camera.errorOccurred.connect(self.failed)
        self.camera.activeChanged.connect(self.on_active)
        self.capture_session.setCamera(self.camera)
        self.video.start()
        self.video.worker.sample.connect(self.on_pose_sample)
        self.video.worker.failed.connect(self.on_pose_error)
        self.camera.start()

    def on_pose_sample(self, timestamp, result):
        if self.video.worker and self.sender() == self.video.worker and self.isVisible():
            self.feet_warning.on_sample(timestamp, result)

    def on_pose_error(self, message):
        if self.video.worker and self.sender() == self.video.worker and self.isVisible():
            self.pose_error = message
            self.feet_warning.reset()
            self.message.setText(f"Pose detection unavailable: {message}")
            self.message.show()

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
        self.hide_recording_badge()
        self.monitor.stop()
        self.target = None
        self.message.setText(f"Recording failed: {message}. Go back to retry.")
        self.message.show()
        self.stop.setEnabled(False)
        self.back.setEnabled(True)
        self.recorder.stop()
        if self.camera:
            self.camera.stop()

    def finish(self, target):
        self.hide_recording_badge()
        self.target = target
        self.stop.setEnabled(False)
        self.back.setEnabled(False)
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.StoppedState:
            self.on_status(self.recorder.recorderState())
        else:
            self.recorder.stop()

    def on_status(self, status):
        if status == QMediaRecorder.RecorderState.RecordingState and self.target is None:
            self.recording_badge.adjustSize()
            self.recording_badge.show()
            self.recording_badge.raise_()
            if self.recording_pulse.state() != QAbstractAnimation.State.Running:
                self.recording_pulse.start()
            if self.pose_error:
                self.message.setText(f"Pose detection unavailable: {self.pose_error}")
                self.message.show()
            else:
                self.message.clear()
                self.message.hide()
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

    def hide_recording_badge(self):
        self.recording_pulse.stop()
        self.recording_badge.hide()

    def hideEvent(self, event):
        self.feet_warning.reset()
        self.hide_recording_badge()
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
