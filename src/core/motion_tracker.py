"""Causal, ordered key-pose detection learned from one complete demonstration."""
from collections import deque
from dataclasses import dataclass

import numpy as np

from .dtw import calculate_dtw
from .mediapipe_skeleton_extractor import BODY_JOINTS
from .motion_profile import ACTIVE_FRACTION, extract_motion_profile
from .pose_sequence import motion_frame, resample_vectors


@dataclass(frozen=True)
class MotionRep:
    start_ms: int
    turns_ms: tuple[int, ...]
    end_ms: int


@dataclass(frozen=True)
class Trace:
    times: np.ndarray
    values: np.ndarray
    mirrored: bool


class MotionReference:
    def __init__(self, sequence):
        profile = extract_motion_profile(sequence)
        if profile["status"] != "ok":
            raise ValueError(profile["reason"])
        self.joints = profile["joint_ids"]
        self.columns = [BODY_JOINTS.index(j) for j in self.joints]
        self.duration = profile["duration_ms"]
        self.start = np.array(profile["start"]["relative_xyz"])
        self.delta = np.array([p["relative_xyz"] for p in profile["turns"]]) - self.start
        self.scale = np.array([profile["excursion"][str(i)] for i in self.joints])
        length = np.linalg.norm(self.delta, axis=2)
        self.active = length >= ACTIVE_FRACTION * self.scale
        # Unit progress means the displacement along the demonstrated direction
        # has reached the turning pose, regardless of the size of that movement.
        self.projection = self.delta / np.maximum(length[:, :, None] ** 2, 1e-8)
        self.mirror = self._mirror_order()
        values = sequence.motion_vectors()[:, self.columns]
        self.features = resample_vectors(sequence.timestamp_ms, values, self.joints)

    def _mirror_order(self):
        # MediaPipe's adjacent body columns are anatomical left / right pairs.
        if len(self.active) != 2 or (self.active[0] & self.active[1]).any():
            return None
        opposite = [i ^ 1 for i in self.columns]
        if set(opposite) != set(self.columns):
            return None
        order = [self.columns.index(i) for i in opposite]
        if not np.array_equal(self.active[0, order], self.active[1]):
            return None
        a = self.delta[0, order][self.active[1]] * [-1, 1, 1]
        b = self.delta[1, self.active[1]]
        if np.sum(a * b) >= .7 * np.linalg.norm(a) * np.linalg.norm(b):
            return order
        return None

    def compare(self, trace):
        values = trace.values
        if trace.mirrored:
            values = values[:, self.mirror].copy()
            values[:, :, 0] *= -1
        # Never interpolate through a long dropout. An occluded joint can be
        # omitted only if each demonstrated phase still has enough evidence.
        times = trace.times - trace.times[0]
        keep, channels = [], []
        for i, joint in enumerate(self.joints):
            try:
                channel = resample_vectors(times, values[:, [i]], [joint])
            except ValueError:
                continue
            keep.append(i)
            channels.append(channel)
        if not keep or (2 * self.active[:, keep].sum(axis=1) < self.active.sum(axis=1)).any():
            raise ValueError("Insufficient joint coverage for every phase")
        reference = self.features.reshape(len(self.features), -1, 3)[:, keep]
        # Compare displacement from each person's initial pose. This removes
        # constant offsets caused by individual limb lengths and viewpoint.
        reference = reference.reshape(len(reference), -1)
        patient = np.hstack(channels)
        cost = calculate_dtw(reference - np.median(reference[:3], axis=0),
                             patient - np.median(patient[:3], axis=0))
        return float(cost / np.sqrt(len(keep))), len(keep)

    def classify(self, values):
        """Return a phase index, 'rest', 'moving', or None for insufficient data."""
        offset = values - self.start
        visible = np.isfinite(offset).all(axis=1)
        mask = self.active & visible
        counts = mask.sum(axis=1)
        if (2 * counts < self.active.sum(axis=1)).any():
            return None
        progress = np.sum(self.projection * offset, axis=2)
        scores = np.where(mask, progress, 0).sum(axis=1) / counts
        if (np.max(np.abs(scores)) <= .28
                and np.mean(np.linalg.norm(offset[visible], axis=1) / self.scale[visible]) < .60):
            return "rest"
        candidates = np.flatnonzero(scores >= .55)
        if not len(candidates):
            return "moving"
        # A later pose may include a joint that was already held at its peak.
        # Resolve ties by comparing the entire visible pose to each candidate.
        k = int(candidates[0])
        if len(candidates) > 1:
            diff = (self.delta[candidates] - offset)[:, visible] / self.scale[visible, None]
            k = int(candidates[np.sum(diff ** 2, axis=(1, 2)).argmin()])
        # A simultaneous movement must not stand in for two separate poses.
        separate = ~(self.active & self.active[k]).any(axis=1)
        if (scores[separate] > .50).any():
            return "moving"
        if (progress[k, mask[k]] < .30).any():
            return "moving"
        return k


class MotionTracker:
    """Advance only after sustained observations. Compare offline after return."""
    HOLD_MS = 65
    GAP_MS = 350
    LEAD_MS = 350

    def __init__(self, reference):
        self.reference = reference
        self.max_ms = max(5000, 3 * reference.duration)
        self.frames = deque()
        self.last_ms = None
        self._reset()

    def _reset(self):
        self.frames.clear()
        self.order = list(range(len(self.reference.active)))
        self.turns = []
        self.ready = False
        self.candidate = None
        self.last_valid = None
        self.hint = "Hold the starting pose shown in the demo."

    def append(self, ms, result):
        return self.update(ms, motion_frame(result))

    def update(self, ms, vectors):
        if self.last_ms is not None and ms <= self.last_ms:
            raise ValueError("Non-increasing capture time")
        self.last_ms = ms
        if ((self.last_valid is not None and ms - self.last_valid > self.GAP_MS)
                or (self.frames and ms - self.frames[0][0] > self.max_ms)):
            self._reset()
        values = vectors[self.reference.columns]
        self.frames.append((ms, values))
        state = self.reference.classify(values)
        if not self.ready or (state == "rest" and not self.turns):
            while self.frames[0][0] < ms - self.LEAD_MS:
                self.frames.popleft()
        if state is None:
            self.candidate = None
            self.hint = "Keep the active joints visible."
            return
        self.last_valid = ms
        if state != self.candidate:
            self.candidate = state
            self.since = ms
            return
        if ms - self.since < self.HOLD_MS or state == "moving":
            return
        if state == "rest":
            self.ready = True
            if len(self.turns) == len(self.order):
                times, samples = zip(*self.frames)
                rep = MotionRep(times[0], tuple(self.turns), ms)
                trace = Trace(np.array(times), np.stack(samples), self.order[0] != 0)
                self._reset()
                self.ready = True
                self.last_valid = ms
                self.frames.append((ms, values))
                self.hint = "Ready for the next repetition."
                return rep, trace
            if not self.turns:
                self.hint = "Ready. Follow the demo."
            return
        if not self.ready or len(self.turns) == len(self.order):
            return
        if not self.turns and state == 1 and self.reference.mirror is not None:
            self.order.reverse()
        if state != self.order[len(self.turns)]:
            return
        self.turns.append(self.since)
        if len(self.turns) == len(self.order):
            self.hint = "Return to the starting pose."
        else:
            self.hint = f"Pose {len(self.turns)} of {len(self.order)} reached. Continue the cycle."
