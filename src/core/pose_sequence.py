"""Time-preserving 3D poses for motion comparison, independent of Qt."""
from dataclasses import dataclass
from io import BytesIO
import json

import cv2
import numpy as np

from .mediapipe_skeleton_extractor import (
    BODY_JOINTS, MIN_CONFIDENCE, MODEL, detect_rgb, image_joints, joint_confidence,
    normalize_pose_3d, video_detector,
)

SCHEMA = {
    "version": 1, "joint_ids": BODY_JOINTS, "model": MODEL.name,
    "normalization": "hip_yaw_torso_ankle_floor_v1", "min_confidence": MIN_CONFIDENCE,
}
ANCHORS = (11, 12, 23, 24, 27, 28)


def pose_frame(result):
    """Keep confidence even when a missing reference invalidates the whole frame."""
    pose = np.full((len(BODY_JOINTS), 3), np.nan, np.float32)
    confidence = np.zeros(len(BODY_JOINTS), np.float32)
    if result.pose_landmarks:
        points = result.pose_landmarks[0]
        confidence[:] = [joint_confidence(points[i]) for i in BODY_JOINTS]
    visible = image_joints(result)
    if not result.pose_world_landmarks or not all(i in visible for i in ANCHORS):
        return pose, confidence
    world = result.pose_world_landmarks[0]
    if not all(np.isfinite([world[i].x, world[i].y, world[i].z]).all() for i in ANCHORS):
        return pose, confidence
    if np.hypot(world[24].x - world[23].x, world[24].z - world[23].z) < 1e-6:
        return pose, confidence
    normalized = normalize_pose_3d(world)
    if normalized is not None:
        keep = np.array([i in visible for i in BODY_JOINTS]) & np.isfinite(normalized).all(axis=1)
        pose[keep] = normalized[keep]
    return pose, confidence


@dataclass
class PoseSequence:
    timestamp_ms: np.ndarray
    pose: np.ndarray
    confidence: np.ndarray
    valid: np.ndarray
    metadata: dict

    def __post_init__(self):
        n = self.timestamp_ms.size
        shape = (n, len(BODY_JOINTS))
        if any(self.metadata.get(k) != v for k, v in SCHEMA.items()):
            raise ValueError("Incompatible skeleton template")
        if (not n or self.timestamp_ms.shape != (n,) or self.timestamp_ms.dtype != np.int64
                or self.timestamp_ms[0] != 0 or np.any(np.diff(self.timestamp_ms) <= 0)):
            raise ValueError("Expected increasing timestamps starting at zero")
        if (self.pose.shape != (*shape, 3) or self.pose.dtype != np.float32
                or self.confidence.shape != shape or self.confidence.dtype != np.float32
                or self.valid.shape != shape or self.valid.dtype != bool
                or not np.isfinite(self.confidence).all()
                or not np.isfinite(self.pose[self.valid]).all()
                or not np.isnan(self.pose[~self.valid]).all()):
            raise ValueError("Invalid pose arrays or validity mask")

    def to_bytes(self):
        stream = BytesIO()
        np.savez_compressed(stream, timestamp_ms=self.timestamp_ms, pose=self.pose,
                            confidence=self.confidence, valid=self.valid,
                            metadata=json.dumps(self.metadata))
        return stream.getvalue()

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as data:
            return cls(data["timestamp_ms"], data["pose"], data["confidence"],
                       data["valid"], json.loads(data["metadata"].item()))

    def features(self, joint_ids, max_gap_ms=100, *, rate_hz=None):
        """Select joints and optionally sample at a common rate on the original time axis."""
        if not len(joint_ids) or max_gap_ms < 0:
            raise ValueError("Select joints and a non-negative gap limit")
        columns = [BODY_JOINTS.index(i) for i in joint_ids]
        t = self.timestamp_ms
        if rate_hz is not None:
            if not 0 < rate_hz <= 1000:
                raise ValueError("Invalid sample rate")
            target = np.arange(int(t[-1] * rate_hz / 1000) + 1) * (1000 / rate_hz)
        else:
            target = t
        out = np.empty((len(target), len(columns), 3), np.float32)
        for j, column in enumerate(columns):
            good = self.valid[:, column]
            if not good[0] or not good[-1]:
                raise ValueError(f"Missing endpoint for joint {BODY_JOINTS[column]}")
            observed = t[good]
            if np.any(np.diff(observed) > max_gap_ms):
                raise ValueError(f"Long gap for joint {BODY_JOINTS[column]}")
            for axis in range(3):
                out[:, j, axis] = np.interp(target, observed, self.pose[good, column, axis])
        return out.reshape(len(target), -1)


class SequenceBuilder:
    """Use one builder per clip or camera interval, passing acquisition times in ms."""

    def __init__(self):
        self.times = []
        self.frames = []

    def append(self, timestamp_ms, result):
        if self.times and timestamp_ms <= self.times[-1]:
            raise ValueError("Non-increasing capture time")
        self.frames.append(pose_frame(result))
        self.times.append(timestamp_ms)

    def finish(self, time_source="capture"):
        if not self.frames:
            raise ValueError("No decoded frames")
        pose, confidence = map(np.stack, zip(*self.frames))
        times = np.array(self.times, dtype=np.int64)
        return PoseSequence(times - times[0], pose, confidence, np.isfinite(pose).all(axis=2),
                            dict(SCHEMA, time_source=time_source))


def video_results(path, detector):
    """Yield the same decoding and detector timestamps for Review and export."""
    video = cv2.VideoCapture(str(path))
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        source = "fps"
        if not np.isfinite(fps) or fps <= 0:
            fps, source = 30.0, "assumed_30fps"
        first = None
        last = -1
        index = 0
        while True:
            ok, frame = video.read()
            if not ok:
                if not index:
                    raise ValueError("Cannot decode video")
                return
            pts = video.get(cv2.CAP_PROP_POS_MSEC)
            if index == 0 and np.isfinite(pts) and pts >= 0:
                first = pts
            timestamp = round(pts - first) if first is not None and np.isfinite(pts) else -1
            if timestamp <= last:
                timestamp = max(last + 1, round(index * 1000 / fps))
                yield_source = source
            else:
                yield_source = "pts"
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            yield timestamp, detect_rgb(detector, rgb, timestamp), yield_source
            last = timestamp
            index += 1
    finally:
        video.release()


def extract_sequence(path, *, cancelled=None):
    builder = SequenceBuilder()
    sources = set()
    with video_detector() as detector:
        for timestamp, result, source in video_results(path, detector):
            if cancelled is not None and cancelled():
                raise InterruptedError("Skeleton extraction cancelled")
            builder.append(timestamp, result)
            sources.add(source)
    return builder.finish("+".join(sorted(sources)))
