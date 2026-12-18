"""Paint video frames in a QWidget so overlays remain visible above the image."""

from PyQt6.QtCore import QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath
from PyQt6.QtMultimedia import QVideoSink
from PyQt6.QtWidgets import QLabel, QSizePolicy, QWidget


class VideoPreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(1, 1)
        self.image = QImage()
        self.hold_last_frame = False
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.receive_frame)
        self.start_time = QLabel(self)
        self.end_time = QLabel(self)
        for label, name in ((self.start_time, "videoStartTime"), (self.end_time, "videoEndTime")):
            label.setObjectName(name)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.set_times(0, 0)

    def set_times(self, start_ms, end_ms):
        self.start_time.setText(f"Start {start_ms / 1000:.3f} s")
        self.end_time.setText(f"End {end_ms / 1000:.3f} s")
        self.start_time.adjustSize()
        self.end_time.adjustSize()
        self._position_times()

    def _position_times(self):
        self.start_time.move(0, max(0, self.height() - self.start_time.height()))
        self.end_time.move(max(0, self.width() - self.end_time.width()),
                           max(0, self.height() - self.end_time.height()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_times()

    def receive_frame(self, frame):
        if self.hold_last_frame and not frame.isValid():
            return
        self.image = frame.toImage() if frame.isValid() else QImage()
        self.update()

    def clear(self):
        self.image = QImage()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 14, 14)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), QColor("black"))
        if not self.image.isNull():
            size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect((self.width() - size.width()) // 2, (self.height() - size.height()) // 2,
                           size.width(), size.height())
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(target, self.image)
