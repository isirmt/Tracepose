"""Combine several repetitions into one representative motion template."""
from io import BytesIO

import numpy as np

from .motion_profile import extract_motion_profile
from .pose_sequence import PoseSequence
from .timing import measured, parameters, stage

POINTS = 101  # 0% to 100% of one repetition
# Positions in the 12 saved joints; the angle is measured at the middle one.
ANGLES = {"left_elbow": (0, 2, 4), "right_elbow": (1, 3, 5),
          "left_shoulder": (2, 0, 6), "right_shoulder": (3, 1, 7),
          "left_hip": (0, 6, 8), "right_hip": (1, 7, 9),
          "left_knee": (6, 8, 10), "right_knee": (7, 9, 11)}


def _resample(times, values):
    """Temporal normalization. Only gaps of 100 ms or less are filled."""
    target = np.linspace(0, times[-1], POINTS)
    out = np.full((POINTS, *values.shape[1:]), np.nan)
    for j in range(values.shape[1]):
        good = np.isfinite(values[:, j]).all(axis=1)
        if not good.any():
            continue
        t = times[good]
        right = np.searchsorted(t, target).clip(0, len(t) - 1)
        left = (right - 1).clip(0)
        inside = (target >= t[0]) & (target <= t[-1])
        short = inside & ((t[right] - t[left] <= 100) | np.isin(target, t))
        for axis in range(3):
            out[short, j, axis] = np.interp(target[short], t, values[good, j, axis])
    return out


def _dtw(a, b):
    """Return (mean distance, path) between two (101, joints, 3) movements."""
    distance = np.linalg.norm(a[:, None] - b[None], axis=3)
    seen = np.isfinite(distance)
    local = np.where(seen, distance, 0).sum(axis=2) / np.maximum(seen.sum(axis=2), 1)
    local[~seen.any(axis=2)] = 1.0
    total = np.full((POINTS + 1, POINTS + 1), np.inf)
    total[0, 0] = 0
    for i in range(POINTS):
        for j in range(POINTS):
            total[i + 1, j + 1] = local[i, j] + min(total[i, j], total[i, j + 1], total[i + 1, j])
    i = j = POINTS
    path = []
    while i and j:
        path.append((i - 1, j - 1))
        i, j = min([(i - 1, j - 1), (i - 1, j), (i, j - 1)], key=lambda step: total[step])
    return total[-1, -1] / len(path), path


def _align(values, path):
    """Move one repetition onto the reference's phases."""
    out = np.full_like(values, np.nan)
    for i in range(POINTS):
        matched = values[[j for k, j in path if k == i]]
        good = np.isfinite(matched)
        out[i] = np.divide(np.where(good, matched, 0).sum(axis=0), good.sum(axis=0),
                           out=np.full(out[i].shape, np.nan), where=good.any(axis=0))
    return out


def _average(stack, confidence):
    """Confidence-weighted mean and standard deviation of (reps, 101, joints, 3)."""
    good = np.isfinite(stack).all(axis=3)
    if len(stack) >= 3:  # outliers: far from the median of the repetitions
        median = np.ma.median(np.ma.masked_invalid(stack), axis=0).filled(np.nan)
        away = np.linalg.norm(stack - median, axis=3)
        typical = np.ma.median(np.ma.masked_invalid(away), axis=0).filled(0)
        good &= ~(away > np.maximum(3 * typical, 0.25))  # 0.25 torso lengths
    weight = np.where(good, confidence, 0)[..., None]
    total = weight.sum(axis=0)
    clean = np.where(good[..., None], stack, 0)
    empty = np.full(clean.shape[1:], np.nan)
    mean = np.divide((clean * weight).sum(axis=0), total, out=empty.copy(), where=total > 0)
    squares = (np.where(good[..., None], stack - mean, 0) ** 2 * weight).sum(axis=0)
    std = np.sqrt(np.divide(squares, total, out=empty.copy(), where=total > 0))
    return mean.astype(np.float32), std.astype(np.float32)


def _angles(pose):
    out = []
    for a, b, c in ANGLES.values():
        u, v = pose[..., a, :] - pose[..., b, :], pose[..., c, :] - pose[..., b, :]
        cos = (u * v).sum(-1) / (np.linalg.norm(u, axis=-1) * np.linalg.norm(v, axis=-1))
        out.append(np.degrees(np.arccos(np.clip(cos, -1, 1))))
    return np.stack(out, axis=-1)


@measured("average_reps")
def average_reps(sequences):
    """Return (template bytes, index of the repetition closest to the average)."""
    times = [s.timestamp_ms for s in sequences]
    parameters(repetitions=len(times), input_frames=[len(t) for t in times],
               durations_ms=[int(t[-1] - t[0]) for t in times], points=POINTS)
    local = [_resample(t, s.motion_vectors()) for t, s in zip(times, sequences)]
    pose = [_resample(t, s.pose) for t, s in zip(times, sequences)]
    confidence = [np.stack([np.interp(np.linspace(0, t[-1], POINTS), t, c)
                            for c in s.confidence.T], axis=1)
                  for t, s in zip(times, sequences)]
    # DTW reference: the repetition most similar to all the others.
    with stage("pairwise_dtw"):
        pairs = [[_dtw(a, b) for b in local] for a in local]
    base = int(np.argmin([sum(d for d, _ in row) for row in pairs]))
    paths = [path for _, path in pairs[base]]
    local = np.stack([_align(v, p) for v, p in zip(local, paths)])
    pose = np.stack([_align(v, p) for v, p in zip(pose, paths)])
    confidence = np.stack([_align(v, p) for v, p in zip(confidence, paths)])

    mean_local, local_std = _average(local, confidence)
    mean_pose, pose_std = _average(pose, confidence)
    duration = int(np.median([t[-1] for t in times]))
    stamps = np.linspace(0, max(duration, POINTS - 1), POINTS).round().astype(np.int64)
    result = PoseSequence(
        stamps, mean_pose, confidence.mean(axis=0).astype(np.float32),
        np.isfinite(mean_pose).all(axis=2),
        dict(sequences[base].metadata, rep_count=len(sequences), duration_ms=duration), mean_local)
    with stage("closest_dtw"):
        closest = int(np.argmin([_dtw(v, mean_local)[0] for v in local]))
    result.metadata["motion_profile"] = extract_motion_profile(result)

    # Extra information; PoseSequence.load ignores these arrays.
    angles = np.ma.masked_invalid(_angles(pose))
    stream = BytesIO()
    with np.load(BytesIO(result.to_bytes())) as data:
        np.savez_compressed(stream, **dict(data), pose_std=pose_std, local_std=local_std,
                            angle_mean=angles.mean(axis=0).filled(np.nan),
                            angle_std=angles.std(axis=0).filled(np.nan),
                            angle_names=np.array(list(ANGLES)))
    return stream.getvalue(), closest
