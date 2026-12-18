"""Patient camera and pose inference share one capture session."""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices

from ui.pose_preview import LivePreview


class CameraPreview(LivePreview):
    live_frame = pyqtSignal(object, object)
    sample = pyqtSignal(object, object)
    unavailable = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.camera = None
        self.capture_session = QMediaCaptureSession(self)
        self.capture_session.setVideoSink(self.sink)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.status.hide()
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            self.status.setText("No camera found. Connect a camera and go back to retry.")
            self.status.show()
            self.unavailable.emit()
            return
        self.camera = QCamera(device, self)
        self.camera.errorOccurred.connect(self._on_camera_error)
        self.capture_session.setCamera(self.camera)
        self.start()
        self.worker.live_frame.connect(self._forward_frame)
        self.worker.sample.connect(self._forward)
        self.camera.start()

    def _forward_frame(self, ms, rgb):
        if self.worker and self.sender() == self.worker:
            self.live_frame.emit(ms, rgb)

    def _forward(self, ms, result):
        if self.worker and self.sender() == self.worker:
            self.sample.emit(ms, result)

    def error(self, message):
        if self.worker and self.sender() == self.worker:
            super().error(message)
            self.status.show()
            self.unavailable.emit()

    def hideEvent(self, event) -> None:
        self._release()
        super().hideEvent(event)

    def _release(self):
        if self.camera is not None:
            self.camera.errorOccurred.disconnect(self._on_camera_error)
            self.camera.stop()
            self.capture_session.setCamera(None)
            self.camera.deleteLater()
            self.camera = None
        self.shutdown()

    def _on_camera_error(self, error, error_string: str) -> None:
        if self.camera and self.sender() == self.camera:
            self._release()
            self.status.setText(f"Unable to start camera: {error_string}")
            self.status.show()
            self.unavailable.emit()
