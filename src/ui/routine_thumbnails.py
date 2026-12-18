"""Load representative repetition checkpoint thumbnails off the UI thread."""

import filecmp

import cv2
from PyQt6.QtCore import QObject, QRunnable, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPainter, QPainterPath, QPixmap

from core.pose_sequence import PoseSequence
from core.timing import measured, parameters, stage


def square_thumbnail(image, size=72, radius=8):
    side = min(image.width(), image.height())
    cropped = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    scaled = QPixmap.fromImage(cropped).scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
    )
    rounded = QPixmap(size, size)
    rounded.fill(Qt.GlobalColor.transparent)
    painter = QPainter(rounded)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, scaled)
    painter.end()
    return rounded


def checkpoint_thumbnail(routine, clips):
    """Decode the first saved turning pose of the representative clip, if available."""
    try:
        representative = next((clip for clip in clips if filecmp.cmp(routine.video_path, clip, shallow=False)), None)
        if representative is None:
            return None
        template = representative.with_suffix(".template")
        if not template.is_file() and len(clips) == 1 and routine.motion_template:
            template = routine.motion_template
        if not template.is_file():
            return None
        profile = PoseSequence.load(template).metadata.get("motion_profile", {})
        turns = profile.get("turns") or []
        if profile.get("status") != "ok" or not turns:
            return None
        timestamp = turns[0].get("timestamp_ms")
        if not isinstance(timestamp, (int, float)) or timestamp < 0:
            return None
        capture = cv2.VideoCapture(str(routine.video_path))
        try:
            if not capture.isOpened():
                return None
            capture.set(cv2.CAP_PROP_POS_MSEC, timestamp)
            ok, frame = capture.read()
            if not ok:
                return None
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            height, width = rgb.shape[:2]
            return QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888).copy()
        finally:
            capture.release()
    except (OSError, ValueError, KeyError, TypeError, cv2.error):
        return None


class ThumbnailSignals(QObject):
    ready = pyqtSignal(int, str, QImage)
    finished = pyqtSignal(int)


class ThumbnailTask(QRunnable):
    def __init__(self, generation, routines):
        super().__init__()
        self.generation = generation
        self.routines = routines
        self.signals = ThumbnailSignals()

    @measured("routine_thumbnails")
    def run(self):
        try:
            parameters(routines=len(self.routines), clips=sum(len(clips) for _, clips in self.routines))
            for routine, clips in self.routines:
                with stage("checkpoint"):
                    image = checkpoint_thumbnail(routine, clips)
                if image is not None:
                    self.signals.ready.emit(self.generation, routine.routine_id, image)
        finally:
            self.signals.finished.emit(self.generation)
