"""Thumbnail timeline for choosing a single video interval."""

import atexit
from math import isfinite

from core.timing import measured, parameters, stage

import cv2
from PyQt6.QtCore import QObject, QPointF, QRunnable, QRectF, QThreadPool, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget


def _wait_for_thumbnail_tasks():
    # QRunnables must finish before Python tears down their signal objects.
    pool = QThreadPool.globalInstance()
    if pool is not None:
        pool.waitForDone()


atexit.register(_wait_for_thumbnail_tasks)


class FrameSignals(QObject):
    ready = pyqtSignal(int, list)


class FrameTask(QRunnable):
    def __init__(self, generation, path):
        super().__init__()
        self.generation = generation
        self.path = path
        self.signals = FrameSignals()

    @measured("timeline_thumbnails")
    def run(self):
        images = []
        capture = cv2.VideoCapture(str(self.path))
        try:
            count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            if capture.isOpened() and count > 0:
                fps = capture.get(cv2.CAP_PROP_FPS)
                parameters(frames=count, fps=fps if isfinite(fps) and fps > 0 else None,
                           estimated_duration_ms=round(count * 1000 / fps) if isfinite(fps) and fps > 0 else None)
                for index in range(10):
                    with stage("seek_decode"):
                        capture.set(cv2.CAP_PROP_POS_FRAMES, round((count - 1) * index / 9))
                        ok, frame = capture.read()
                    if not ok:
                        continue
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    height, width = rgb.shape[:2]
                    parameters(width=width, height=height)
                    image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888)
                    images.append(image.copy())
        except (cv2.error, OSError, ValueError):
            images = []
        finally:
            parameters(thumbnails=len(images))
            capture.release()
            self.signals.ready.emit(self.generation, images)


class ClipTimeline(QWidget):
    rangeChanged = pyqtSignal(int, int)
    seekRequested = pyqtSignal(int)
    HANDLE = 10

    def __init__(self, parent=None, *, selectable=True):
        super().__init__(parent)
        self.duration = 0
        self.start = self.end = self.position = 0
        self.frames = []
        self.missing_feet = []
        self.dragging = None
        self.selectable = selectable
        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Video timeline; drag the left and right handles to select a repetition")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip("Drag the handles to select a range. Click to preview. "
                        "Use arrow keys for the start, or Shift + arrow keys for the end.")
        self.setMouseTracking(True)

    def set_duration(self, duration):
        self.duration = max(0, duration)
        self.update()

    def set_range(self, start, end):
        self.start, self.end = start, end
        self.update()

    def set_position(self, position):
        self.position = position
        self.update()

    def set_missing_feet(self, intervals):
        self.missing_feet = list(intervals)
        self.update()

    def _x(self, ms):
        width = max(1, self.width() - self.HANDLE * 2)
        return self.HANDLE + width * ms / max(1, self.duration)

    def _time(self, x):
        width = max(1, self.width() - self.HANDLE * 2)
        return max(0, min(self.duration, round((x - self.HANDLE) * self.duration / width)))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, right = self.HANDLE, self.width() - self.HANDLE
        track = QRectF(left, 4, max(1, right - left), self.height() - 8)
        # Keep the compact playback track visible while thumbnails are loading
        # or when the video decoder cannot provide them.
        track_color = "#a7bbc2" if getattr(self, "compact", False) else "#dce5e9"
        painter.fillRect(track, QColor(track_color))
        if self.frames:
            width = track.width() / len(self.frames)
            for index, frame in enumerate(self.frames):
                target = QRectF(left + index * width, track.top(), width + 1, track.height())
                source = QRectF(frame.rect())
                aspect = target.width() / target.height()
                if source.width() / source.height() > aspect:
                    cropped_width = source.height() * aspect
                    source.setLeft((source.width() - cropped_width) / 2)
                    source.setWidth(cropped_width)
                else:
                    cropped_height = source.width() / aspect
                    source.setTop((source.height() - cropped_height) / 2)
                    source.setHeight(cropped_height)
                painter.drawImage(target, frame, source)
        if self.selectable:
            start, end = self._x(self.start), self._x(self.end)
            painter.fillRect(QRectF(left, track.top(), max(0, start - left), track.height()), QColor(18, 35, 43, 150))
            painter.fillRect(QRectF(end, track.top(), max(0, right - end), track.height()), QColor(18, 35, 43, 150))
            if self.duration:
                for first, last in self.missing_feet:
                    first, last = max(0, first), min(self.duration, last)
                    if last > first:
                        x1, x2 = self._x(first), self._x(last)
                        painter.fillRect(QRectF(x1, track.top(), max(1, x2 - x1), track.height()),
                                         QColor(255, 205, 65, 90))
            painter.setPen(QPen(QColor("#1f5966"), 3))
            painter.drawRect(QRectF(start, track.top() + 1, max(0, end - start), track.height() - 2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#1f5966"))
            for x in (start, end):
                painter.drawRoundedRect(QRectF(x - 5, track.top(), 10, track.height()), 4, 4)
        painter.setPen(QPen(QColor("white"), 2))
        painter.drawLine(QPointF(self._x(self.position), track.top()), QPointF(self._x(self.position), track.bottom()))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.duration:
            return
        x = event.position().x()
        start_distance, end_distance = abs(x - self._x(self.start)), abs(x - self._x(self.end))
        if min(start_distance, end_distance) <= 16:
            self.dragging = "start" if start_distance <= end_distance else "end"
            self._drag(x)
        else:
            self.seekRequested.emit(self._time(x))

    def mouseMoveEvent(self, event):
        if self.dragging:
            self._drag(event.position().x())
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif self.duration and min(abs(event.position().x() - self._x(self.start)),
                                   abs(event.position().x() - self._x(self.end))) <= 16:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.unsetCursor()

    def leaveEvent(self, event):
        if not self.dragging:
            self.unsetCursor()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = None
            x = event.position().x()
            if not self.rect().contains(event.position().toPoint()) or min(
                abs(x - self._x(self.start)), abs(x - self._x(self.end))
            ) > 16:
                self.unsetCursor()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and self.duration:
            step = max(1, self.duration // 100)
            direction = -1 if event.key() == Qt.Key.Key_Left else 1
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.rangeChanged.emit(self.start, max(self.start + 1, min(self.duration, self.end + direction * step)))
            else:
                self.rangeChanged.emit(max(0, min(self.end - 1, self.start + direction * step)), self.end)
            event.accept()
            return
        super().keyPressEvent(event)

    def _drag(self, x):
        value = self._time(x)
        if self.dragging == "start":
            value = min(value, max(0, self.end - 1))
            self.rangeChanged.emit(value, self.end)
        else:
            value = max(value, min(self.duration, self.start + 1))
            self.rangeChanged.emit(self.start, value)


class SeekTimeline(ClipTimeline):
    """Thumbnail timeline with slider-compatible seeking and no range handles."""

    valueChanged = pyqtSignal(int)
    seekStarted = pyqtSignal()
    seekFinished = pyqtSignal(int)

    def __init__(self, parent=None, *, compact=False):
        super().__init__(parent, selectable=False)
        self.compact = compact
        if compact:
            self.setFixedHeight(44)
        self.setAccessibleName("Video playback position")
        self.setToolTip("Click or drag to seek. Use the arrow keys to move the playhead.")
        self._generation = 0
        self._tasks = {}

    def set_source(self, path):
        self._generation += 1
        self.frames = []
        self.setValue(0)
        self.setMaximum(0)
        self.update()
        if path:
            task = FrameTask(self._generation, path)
            self._tasks[self._generation] = task
            task.signals.ready.connect(self._frames_ready)
            QThreadPool.globalInstance().start(task)

    def _frames_ready(self, generation, images):
        self._tasks.pop(generation, None)
        if generation == self._generation:
            self.frames = images
            self.update()

    def setRange(self, minimum, maximum):
        self.setMaximum(maximum)

    def setMaximum(self, maximum):
        self.set_duration(maximum)
        self.setValue(min(self.position, self.duration))

    def maximum(self):
        return self.duration

    def value(self):
        return self.position

    def setValue(self, value):
        value = max(0, min(self.duration, int(value)))
        if value != self.position:
            self.set_position(value)
            self.valueChanged.emit(value)

    def isSliderDown(self):
        return self.dragging == "seek"

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.duration:
            self.dragging = "seek"
            self.seekStarted.emit()
            self.setValue(self._time(event.position().x()))
            event.accept()

    def mouseMoveEvent(self, event):
        if self.dragging == "seek":
            self.setValue(self._time(event.position().x()))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.dragging == "seek":
            self.setValue(self._time(event.position().x()))
            self.dragging = None
            self.seekFinished.emit(self.position)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and self.duration:
            direction = -1 if event.key() == Qt.Key.Key_Left else 1
            self.setValue(self.position + direction * max(1, self.duration // 100))
            event.accept()
        else:
            QWidget.keyPressEvent(self, event)
