"""Learn the ordered poses of one cycle without assuming an exercise type."""

from .timing import measured, parameters
import numpy as np

from .mediapipe_skeleton_extractor import BODY_JOINTS
from .pose_sequence import ROOT, PoseSequence, resample_vectors


PROFILE_VERSION = 2
RATE_HZ = 30
MIN_DURATION_MS = 500
MIN_EXCURSION = 0.10  # torso lengths
RELATIVE_CUTOFF = 0.35
ACTIVE_FRACTION = 0.55

JOINT_NAMES = dict(zip(BODY_JOINTS, (
    "L shoulder", "R shoulder", "L elbow", "R elbow", "L wrist", "R wrist",
    "L hip", "R hip", "L knee", "R knee", "L ankle", "R ankle",
)))


def _smooth(x):
    padded = np.pad(x, ((2, 2), (0, 0)), mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, 5, axis=0), axis=-1)


def _peaks(signal):
    """Yield the middle of each sustained peak plateau, with hysteresis."""
    start = None
    for index, value in enumerate(signal):
        if start is None and value >= 0.65:
            start = index
        if start is not None and (value <= 0.30 or index == len(signal) - 1):
            if index - start >= 3:
                peak = start + int(signal[start:index].argmax())
                left = right = peak
                while left > 0 and signal[left - 1] >= 0.95 * signal[peak]:
                    left -= 1
                while right + 1 < len(signal) and signal[right + 1] >= 0.95 * signal[peak]:
                    right += 1
                yield (left + right) // 2
            start = None


def _turns(activity):
    """Merge concurrent peaks while retaining successive distinct poses."""
    candidates = [(i, k) for k, signal in enumerate(activity.T) for i in _peaks(signal)]
    turns = []
    for index, k in sorted(candidates):
        if turns:
            last, prev = turns[-1]
            if index - last < 5 or (k != prev and activity[last, k] > ACTIVE_FRACTION
                                     and activity[index, prev] > ACTIVE_FRACTION
                                     and activity[last:index, k].min() > .30):
                continue
        turns.append((index, k))
    return [index for index, _ in turns]


@measured("motion_profile")
def extract_motion_profile(sequence: PoseSequence) -> dict:
    """Return JSON-safe metadata. Never change the source poses or DTW settings."""
    duration = int(sequence.timestamp_ms[-1])
    parameters(frames=len(sequence.timestamp_ms), duration_ms=duration, rate_hz=RATE_HZ)
    excluded = []
    profile = {"version": PROFILE_VERSION, "duration_ms": duration, "excluded_ids": excluded}

    def unavailable(reason):
        return {**profile, "status": "unavailable", "reason": reason}

    if duration < MIN_DURATION_MS:
        return unavailable("Clip too short. Select one complete repetition.")

    local = sequence.motion_vectors()
    vectors = {}
    excursions = {}
    noise = {}
    for column, joint in enumerate(BODY_JOINTS):
        try:
            relative = resample_vectors(sequence.timestamp_ms, local[:, [column]], [joint],
                                        rate_hz=RATE_HZ).astype(np.float64)
        except ValueError:
            excluded.append(joint)
            continue
        vectors[joint] = relative
        smooth = _smooth(relative)
        baseline = np.median(smooth[:3], axis=0)
        excursions[joint] = np.linalg.norm(smooth - baseline, axis=1)
        noise[joint] = np.median(np.linalg.norm(np.diff(relative, axis=0), axis=1))

    if not excursions:
        return unavailable("Missing endpoints or gaps over 100 ms. Check visibility.")
    amplitudes = {j: float(np.percentile(d, 95)) for j, d in excursions.items()}
    profile["excursion"] = {str(j): round(v, 5) for j, v in amplitudes.items()}
    reliable = [j for j, v in amplitudes.items() if v >= max(MIN_EXCURSION, 4 * noise[j])]
    if not reliable:
        return unavailable("No clear movement. Check the clip or tracking quality.")
    cutoff = max(amplitudes[j] for j in reliable) * RELATIVE_CUTOFF
    joints = [j for j in reliable if amplitudes[j] >= cutoff]

    # Find sustained departures per joint. Averaging all channels first hides
    # movements where different parts of the body take turns.
    activity = np.stack([excursions[j] / amplitudes[j] for j in joints], axis=1)
    if np.max(np.median(activity[-3:], axis=0)) > 0.40:
        return unavailable("No return to the starting pose. Adjust the end of the clip.")
    turns = _turns(activity)
    if not turns or turns[0] < 3 or turns[-1] >= len(activity) - 3:
        return unavailable("No distinct turning pose inside the clip.")

    def key_pose(index, timestamp):
        window = slice(max(0, index - 2), index + 3)
        frame = int(np.argmin(np.abs(sequence.timestamp_ms - timestamp)))
        xyz = [sequence.pose[frame, BODY_JOINTS.index(j)].tolist()
               if sequence.valid[frame, BODY_JOINTS.index(j)] else None for j in joints]
        # Keep the features that defined the turn, even if their roots were static.
        relative = [np.median(vectors[j][window], axis=0).tolist() for j in joints]
        return {"timestamp_ms": timestamp, "frame": frame, "xyz": xyz, "relative_xyz": relative}

    start = key_pose(0, 0)
    poses = [key_pose(i, round(i * 1000 / RATE_HZ)) for i in turns]
    displacements = np.array([pose["relative_xyz"] for pose in poses]) - start["relative_xyz"]
    scale = np.array([amplitudes[j] for j in joints])
    directions = (displacements / scale[:, None]).reshape(len(poses), -1)
    lengths = np.linalg.norm(directions, axis=1)
    if not (np.linalg.norm(displacements, axis=2) >= ACTIVE_FRACTION * scale).any(axis=1).all():
        return unavailable("Unstable turning pose.")
    directions /= lengths[:, None]
    if np.any(np.triu(directions @ directions.T, k=1) > .85):
        return unavailable("Repeated turning pose. Select one complete cycle.")

    return {
        **profile, "status": "ok", "joint_ids": joints, "root_ids": [ROOT.get(j) for j in joints],
        "start": start, "turn": poses[0], "turns": poses,
        "end": key_pose(len(activity) - 1, duration),
    }


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    from .compare_recordings import load_recording

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="One video or .template")
    args = parser.parse_args()
    print(json.dumps(extract_motion_profile(load_recording(args.path)), indent=2, allow_nan=False))
