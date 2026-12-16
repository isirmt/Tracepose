"""Causal squat segmentation from image-space hip height, independent of Qt."""

from collections import deque
from dataclasses import dataclass
from math import isfinite
from statistics import median

from .mediapipe_skeleton_extractor import image_joints, video_detector
from .pose_sequence import SequenceBuilder, video_results


@dataclass(frozen=True)
class Repetition:
    start_ms: int
    bottom_ms: int
    end_ms: int


class SquatDetector:
    """Feed capture times and the mean image Y of the two hips, positive down."""

    # Fractions of image height for a fixed camera and a full-body view.
    DOWN = 0.050
    UP = 0.020
    HOLD_MS = 130
    GAP_MS = 300
    MAX_REP_MS = 15000
    LEAD_MS = 250

    def __init__(self):
        self.last_ms = None
        self._reset()

    def _reset(self):
        self.standing_y = None
        self.last_valid = None
        self.recent = deque(maxlen=3)
        self.calibration = deque()
        self.start_ms = None
        self.down_since = self.up_since = None
        self.reached_bottom = False

    def update(self, ms: int, hip_y: float | None) -> Repetition | None:
        if self.last_ms is not None and ms <= self.last_ms:
            raise ValueError("Expected increasing capture times")
        self.last_ms = ms
        if ((self.last_valid is not None and ms - self.last_valid > self.GAP_MS)
                or (self.start_ms is not None and ms - self.start_ms > self.MAX_REP_MS)):
            self._reset()
        if hip_y is None or not isfinite(hip_y) or not 0 <= hip_y <= 1:
            self.down_since = self.up_since = None
            self.recent.clear()
            return None

        self.last_valid = ms
        self.recent.append(hip_y)
        y = median(self.recent)
        if self.standing_y is None:
            self.calibration.append((ms, y))
            while self.calibration and ms - self.calibration[0][0] > 900:
                self.calibration.popleft()
            if ms - self.calibration[0][0] >= 600:
                values = [v for _, v in self.calibration]
                if max(values) - min(values) <= self.UP:
                    self.standing_y = median(values)
                    self.ready_ms = ms
            return None

        if self.start_ms is None:
            if y - self.standing_y < self.UP:
                # A slow descent must not drag the standing baseline down with it.
                if y < self.standing_y:
                    self.standing_y += 0.1 * (y - self.standing_y)
                return None
            self.start_ms = max(self.ready_ms, ms - self.LEAD_MS)
            self.descent_ms = ms
            self.bottom_ms, self.lowest_y = ms, y

        if y > self.lowest_y:
            self.bottom_ms, self.lowest_y = ms, y
        drop = y - self.standing_y
        if drop >= self.DOWN:
            if self.down_since is None:
                self.down_since = ms
            if ms - self.down_since >= self.HOLD_MS:
                self.reached_bottom = True
        else:
            self.down_since = None

        if drop > self.UP:
            self.up_since = None
            return None
        if self.up_since is None:
            self.up_since = ms
        if ms - self.up_since < self.HOLD_MS:
            return None

        rep = None
        if self.reached_bottom and ms - self.descent_ms >= 500:
            rep = Repetition(self.start_ms, self.bottom_ms, ms)
        self.start_ms = self.down_since = self.up_since = None
        self.reached_bottom = False
        self.ready_ms = ms
        self.standing_y = y
        return rep


class SquatTracker:
    """Keep a short lead-in and the current attempt, including invalid 3D poses."""

    def __init__(self):
        self.detector = SquatDetector()
        self.lead_in = deque()
        self.builder = None

    def append(self, ms, result):
        points = image_joints(result)
        hip_y = (points[23][1] + points[24][1]) / 2 if 23 in points and 24 in points else None
        rep = self.detector.update(ms, hip_y)
        if rep is None and self.detector.start_ms is None:
            self.builder = None
            self.lead_in.append((ms, result))
            while self.lead_in[0][0] < ms - self.detector.LEAD_MS:
                self.lead_in.popleft()
            return None

        # Normalize as samples arrive, rather than processing an entire rep on return.
        if self.builder is None:
            self.builder = SequenceBuilder()
            for timestamp, sample in self.lead_in:
                if timestamp >= self.detector.start_ms:
                    self.builder.append(timestamp, sample)
            self.lead_in.clear()
        self.builder.append(ms, result)
        if rep is None:
            return None
        builder, self.builder = self.builder, None
        # The lead-in can fall between frames. Report actual capture bounds.
        return Repetition(builder.times[0], rep.bottom_ms, ms), builder.finish()


def replay(path):
    """Feed original capture timestamps through the live tracker, without lookahead."""
    tracker = SquatTracker()
    with video_detector() as detector:
        for ms, result, _ in video_results(path, detector):
            completed = tracker.append(ms, result)
            if completed:
                yield completed


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Replay a squat video in capture order.")
    parser.add_argument("video")
    args = parser.parse_args()
    count = 0
    for count, (rep, sequence) in enumerate(replay(args.video), 1):
        print(f"#{count}  start={rep.start_ms}  bottom={rep.bottom_ms}  end={rep.end_ms} ms",
              flush=True)
    print(f"Completed: {count}")
