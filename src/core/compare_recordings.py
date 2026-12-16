"""Compare two manually selected motion intervals from videos or v1 templates."""

import argparse
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from .dtw import calculate_dtw
from .pose_sequence import PoseSequence, extract_sequence


def load_recording(path: Path) -> PoseSequence:
    if path.suffix.lower() == ".template":
        return PoseSequence.load(path)
    return extract_sequence(path)


def interval_features(sequence, bounds, joints):
    """Validate gaps inside the selected interval only, before resampling."""
    times = sequence.timestamp_ms
    if bounds is not None:
        start, end = bounds
        if not 0 <= start < end <= times[-1]:
            raise ValueError(f"Expected 0 <= start < end <= {times[-1]} ms")
        first = times.searchsorted(start)
        stop = times.searchsorted(end, side="right")
        if stop - first < 2:
            raise ValueError("Interval contains fewer than two frames")
        region = slice(first, stop)
        sequence = PoseSequence(
            times[region] - times[first], sequence.pose[region],
            sequence.confidence[region], sequence.valid[region], sequence.metadata,
        )
    features = sequence.features(joints, rate_hz=30, max_gap_ms=100)
    if len(features) < 2:
        raise ValueError("Interval too short for motion comparison at 30 Hz")
    return features


def controls(reference):
    """Synthetic checks on already validated features, independent of the patient."""
    yield "self", reference
    slower = np.empty((2 * len(reference) - 1, reference.shape[1]), dtype=np.float32)
    slower[::2] = reference
    slower[1::2] = (reference[:-1] + reference[1:]) / 2
    yield "synthetic_half_speed", slower
    yield "synthetic_half_displacement", (reference + reference[0]) / 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("patient", type=Path)
    for role in ("reference", "patient"):
        parser.add_argument(f"--{role}-ms", nargs=2, type=int, metavar=("START", "END"),
                            help="Inclusive timestamps in ms (default: full recording)")
    parser.add_argument("--joints", nargs="+", type=int, default=[23, 24, 25, 26, 27, 28],
                        help="Ordered joint IDs (default: both hips, knees and ankles)")
    parser.add_argument("--controls", action="store_true", help="Also run reference checks")
    args = parser.parse_args()
    if len(set(args.joints)) != len(args.joints):
        parser.error("Joint IDs must be unique")

    role = "reference"
    try:
        source = load_recording(args.reference)
        x = interval_features(source, args.reference_ms, args.joints)
        role = "patient"
        if args.reference.resolve() != args.patient.resolve():
            source = load_recording(args.patient)
        y = interval_features(source, args.patient_ms, args.joints)
    except (OSError, ValueError, KeyError, RuntimeError, BadZipFile, EOFError) as error:
        parser.error(f"{role} unavailable: {error}")

    print(f"joints={args.joints} rate=30Hz reference_frames={len(x)}")
    print(f"comparison frames={len(y)} distance={calculate_dtw(x, y):.6f}")
    if args.controls:
        for label, sample in controls(x):
            print(f"{label} frames={len(sample)} distance={calculate_dtw(x, sample):.6f}")


if __name__ == "__main__":
    main()
