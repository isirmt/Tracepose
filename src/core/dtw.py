"""Compare two complete repetitions of a movement."""

from math import dist, inf

import numpy as np


def _validate_sequence(sequence: np.ndarray, name: str) -> None:
    if not isinstance(sequence, np.ndarray) or sequence.dtype != np.float32:
        raise TypeError(f"{name} must be a float32 NumPy array")
    if sequence.ndim != 2 or sequence.size == 0:
        raise ValueError(f"{name} must be a non-empty 2D array")
    if not all(np.isfinite(frame).all() for frame in sequence):
        raise ValueError(f"{name} contains non-finite values")


def calculate_dtw(reference: np.ndarray, patient: np.ndarray) -> float:
    """Return mean Euclidean distance along the minimum-cost DTW path.

    Rows are frames, with matching feature order and sampling rate in both
    sequences. All features share one path from first to last frame.
    """
    _validate_sequence(reference, "reference")
    _validate_sequence(patient, "patient")
    if reference.shape[1] != patient.shape[1]:
        raise ValueError("Sequences must have the same number of features")

    # Tuple ordering minimizes total cost, then path length on ties.
    previous = [(0.0, 0)] + [(inf, 0)] * len(patient)
    for frame in reference:
        current = [(inf, 0)]
        for j, other in enumerate(patient, start=1):
            cost, length = min(previous[j - 1], previous[j], current[j - 1])
            current.append((cost + dist(frame, other), length + 1))
        previous = current

    cost, length = previous[-1]
    return cost / length
