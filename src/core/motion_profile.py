"""Describe one out-and-back movement without assuming an exercise type."""

import numpy as np

from .mediapipe_skeleton_extractor import BODY_JOINTS
from .pose_sequence import PoseSequence


PROFILE_VERSION = 1
RATE_HZ = 30
MIN_DURATION_MS = 500
MIN_EXCURSION = 0.10  # torso lengths
RELATIVE_CUTOFF = 0.35

# Remove translation of the limb root. Hips retain height above the ankle floor.
ROOT = {11: 23, 12: 24, 13: 11, 14: 12, 15: 11, 16: 12,
        25: 23, 26: 24, 27: 23, 28: 24}
JOINT_NAMES = dict(zip(BODY_JOINTS, (
    "L shoulder", "R shoulder", "L elbow", "R elbow", "L wrist", "R wrist",
    "L hip", "R hip", "L knee", "R knee", "L ankle", "R ankle",
)))


def _smooth(x):
    padded = np.pad(x, ((2, 2), (0, 0)), mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, 5, axis=0), axis=-1)


def extract_motion_profile(sequence: PoseSequence) -> dict:
    """Return JSON-safe metadata. Never change the source poses or DTW settings."""
    duration = int(sequence.timestamp_ms[-1])
    excluded = []
    profile = {"version": PROFILE_VERSION, "duration_ms": duration, "excluded_ids": excluded}

    def unavailable(reason):
        return {**profile, "status": "unavailable", "reason": reason}

    if duration < MIN_DURATION_MS:
        return unavailable("Clip too short. Select one complete repetition.")

    positions = {}
    for joint in BODY_JOINTS:
        try:
            positions[joint] = sequence.features([joint], rate_hz=RATE_HZ).astype(np.float64)
        except ValueError:
            # A hidden wrist need not invalidate a usable leg movement.
            excluded.append(joint)

    if not positions:
        return unavailable("Missing endpoints or gaps over 100 ms. Check full-body visibility.")

    vectors = {}
    excursions = {}
    noise = {}
    for joint, xyz in positions.items():
        root = ROOT.get(joint)
        if root is not None and root not in positions:
            excluded.append(joint)
            continue
        relative = xyz - positions[root] if root is not None else xyz
        vectors[joint] = relative
        smooth = _smooth(relative)
        baseline = np.median(smooth[:3], axis=0)
        excursions[joint] = np.linalg.norm(smooth - baseline, axis=1)
        noise[joint] = np.median(np.linalg.norm(np.diff(relative, axis=0), axis=1))

    if not excursions:
        return unavailable("Missing limb reference points.")
    amplitudes = {j: float(np.percentile(d, 95)) for j, d in excursions.items()}
    profile["excursion"] = {str(j): round(v, 5) for j, v in amplitudes.items()}
    reliable = [j for j, v in amplitudes.items() if v >= max(MIN_EXCURSION, 4 * noise[j])]
    if not reliable:
        return unavailable("No clear movement. Check the clip or tracking quality.")
    cutoff = max(amplitudes[j] for j in reliable) * RELATIVE_CUTOFF
    joints = [j for j in reliable if amplitudes[j] >= cutoff]

    # Equalize the contribution of each selected joint before locating the turn.
    activity = np.mean([np.minimum(excursions[j] / amplitudes[j], 1.1) for j in joints], axis=0)
    if np.median(activity[-3:]) > 0.40:
        return unavailable("No return to the starting pose. Adjust the end of the clip.")
    # Count distinct departures using hysteresis so a held pose stays one event.
    away = False
    events = 0
    for value in activity:
        if value >= 0.65 and not away:
            events += 1
            away = True
        elif value <= 0.30:
            away = False
    if events != 1:
        return unavailable("Expected one clear repetition. Adjust the clip boundaries.")

    peak = int(np.argmax(activity))
    # Use the midpoint of the contiguous peak plateau, not its first frame.
    near_peak = activity >= 0.95 * activity[peak]
    left = right = peak
    while left > 0 and near_peak[left - 1]:
        left -= 1
    while right + 1 < len(activity) and near_peak[right + 1]:
        right += 1
    turn = (left + right) // 2
    if turn < 3 or turn >= len(activity) - 3:
        return unavailable("Turning pose too close to a clip boundary.")

    def key_pose(index, timestamp):
        window = slice(max(0, index - 2), index + 3)
        xyz = [np.median(positions[j][window], axis=0).tolist() for j in joints]
        # Keep the features that defined the turn, even if their roots were static.
        relative = [np.median(vectors[j][window], axis=0).tolist() for j in joints]
        frame = int(np.argmin(np.abs(sequence.timestamp_ms - timestamp)))
        return {"timestamp_ms": timestamp, "frame": frame, "xyz": xyz, "relative_xyz": relative}

    return {
        **profile, "status": "ok", "joint_ids": joints, "root_ids": [ROOT.get(j) for j in joints],
        "start": key_pose(0, 0),
        "turn": key_pose(turn, round(turn * 1000 / RATE_HZ)),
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
