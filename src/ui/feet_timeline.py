"""Analyze foot visibility in a video without blocking the editing screen."""

import logging
from threading import Event
from time import monotonic

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal

from core.mediapipe_skeleton_extractor import LEFT_ANKLE, RIGHT_ANKLE, image_joints, video_detector
from core.pose_sequence import video_results


class VisibilityIntervals:
    """Build missing-foot intervals on the original video timeline."""

    def __init__(self):
        self.intervals = []
        self.start = None
        self.last = None
        self.step = 33

    def add(self, timestamp, result):
        if self.last is not None:
            self.step = max(1, timestamp - self.last)
        self.last = timestamp
        joints = image_joints(result)
        missing = LEFT_ANKLE not in joints or RIGHT_ANKLE not in joints
        if missing and self.start is None:
            self.start = timestamp
        elif not missing and self.start is not None:
            self.intervals.append((self.start, timestamp))
            self.start = None

    def snapshot(self):
        intervals = list(self.intervals)
        if self.start is not None:
            intervals.append((self.start, self.last + self.step))
        return intervals


class VisibilitySignals(QObject):
    updated = pyqtSignal(int, list)
    finished = pyqtSignal(int, bool)


class VisibilityTask(QRunnable):
    def __init__(self, generation, path):
        super().__init__()
        self.generation = generation
        self.path = path
        self.signals = VisibilitySignals()
        self.cancelled = Event()
        self.done = Event()

    def cancel(self):
        self.cancelled.set()

    def run(self):
        completed = False
        intervals = VisibilityIntervals()
        try:
            if not self.cancelled.is_set():
                with video_detector() as detector:
                    last_update = monotonic()
                    for timestamp, result, _ in video_results(self.path, detector):
                        if self.cancelled.is_set():
                            break
                        intervals.add(timestamp, result)
                        if monotonic() - last_update >= .25:
                            self.signals.updated.emit(self.generation, intervals.snapshot())
                            last_update = monotonic()
                    else:
                        completed = True
            if completed:
                self.signals.updated.emit(self.generation, intervals.snapshot())
        except Exception:
            logging.exception("Could not analyze foot visibility for the timeline")
        finally:
            self.done.set()
            self.signals.finished.emit(self.generation, completed)
