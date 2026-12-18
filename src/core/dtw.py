"""Dynamic time warping for the skeleton time series.

Two entry points live here, for two different questions:

* ``calculate_dtw(reference, patient)`` - HOW SIMILAR are two movements?  Compares one
  reference repetition with one patient repetition (both already cut to one repetition)
  and returns a single distance.  This is the function requested in the team handoff.

* ``detect(...)`` - WHERE are the repetitions?  Slides a one-cycle template along a long
  patient recording (subsequence DTW) and returns every completed repetition.  Used by
  ``counter.py``.

The two use different local-cost scales on purpose: ``calculate_dtw`` follows the handoff
(Euclidean distance between frame vectors), while ``detect`` uses the RMS difference
(Euclidean / sqrt(D)) because its thresholds were tuned on that scale.  Do not compare
numbers across the two.
"""
from dataclasses import dataclass

from .timing import measured, parameters
import numpy as np
from scipy.ndimage import minimum_filter1d

INF = float("inf")


def _as_series(x, name):
    """Validate a (frames, features) array.  Missing data is an error, never zero-filled."""
    if not isinstance(x, np.ndarray) or x.dtype != np.float32:
        raise TypeError(f"{name} must be a float32 NumPy array")
    a = x
    if a.ndim != 2 or a.shape[0] == 0 or a.shape[1] == 0:
        raise ValueError(f"{name} must be a non-empty (frames, features) array, got shape {a.shape}")
    if not np.isfinite(a).all():
        raise ValueError(f"{name} contains NaN or infinite values; skip scoring and report the "
                         "missing data instead of filling it in")
    return a


@measured("dtw")
def calculate_dtw(reference: np.ndarray, patient: np.ndarray) -> float:
    """DTW distance between a reference movement and a patient movement (lower = more similar).

    reference: (N, D) float array, one row per frame.
    patient:   (M, D) float array, same joint order and sampling rate; M may differ from N.

    One shared warping path is used for all D columns.  The local cost of a cell is the
    Euclidean distance between the two frame vectors; the cost of the cheapest path
    (steps: diagonal, down, right) is divided by the number of cells on that path, so the
    result does not grow just because a recording is long.  Identical inputs give 0.0.

    Raises TypeError unless both inputs are float32 NumPy arrays. Raises ValueError
    for empty or non-2D input, a different number of columns, or any
    NaN/inf (use PoseSequence.features(), which already rejects long gaps).
    """
    ref = _as_series(reference, "reference")
    pat = _as_series(patient, "patient")
    parameters(reference_frames=len(ref), patient_frames=len(pat), features=ref.shape[1])
    if ref.shape[1] != pat.shape[1]:
        raise ValueError(f"reference has {ref.shape[1]} columns but patient has {pat.shape[1]}")

    # Convert before subtraction to avoid overflow in float32, and keep only one
    # row of frame distances and the previous row of accumulated costs.
    pat64 = pat.astype(np.float64)
    m = len(pat)
    row = np.linalg.norm(pat64 - ref[0].astype(np.float64), axis=1).tolist()
    prev_d = np.cumsum(row).tolist()
    prev_len = list(range(1, m + 1))
    for i in range(1, len(ref)):
        row = np.linalg.norm(pat64 - ref[i].astype(np.float64), axis=1).tolist()
        cur_d = [prev_d[0] + row[0]] + [0.0] * (m - 1)
        cur_len = [prev_len[0] + 1] + [0] * (m - 1)
        for j in range(1, m):
            diag, up, left = prev_d[j - 1], prev_d[j], cur_d[j - 1]
            if diag <= up and diag <= left:
                best, steps = diag, prev_len[j - 1]
            elif up <= left:
                best, steps = up, prev_len[j]
            else:
                best, steps = left, cur_len[j - 1]
            cur_d[j] = best + row[j]
            cur_len[j] = steps + 1
        prev_d, prev_len = cur_d, cur_len
    return float(prev_d[-1] / prev_len[-1])


# ------------------------------------------------------------------ repetition detection

@dataclass
class Detection:
    start_t: float          # when the cycle started (s)
    end_t: float            # when the cycle was completed (s)
    cost: float             # mean DTW cost (lower = better match)
    amp_ratio: float        # movement range relative to the demonstration
    reported_t: float = None  # when a live counter announced it (s)

    @property
    def duration(self):
        return self.end_t - self.start_t


def subsequence_dtw(template, stream):
    """Accumulated cost matrix D[m, n] and step directions (0 diag, 1 up, 2 left)."""
    m, n = len(template), len(stream)
    C = np.sqrt(np.mean((template[:, None, :] - stream[None, :, :]) ** 2, axis=2))
    D = np.full((m, n), INF)
    dirs = np.zeros((m, n), dtype=np.int8)
    D[0] = C[0]                      # free start: template may begin at any frame
    for i in range(1, m):
        prev = D[i - 1]
        diag = np.concatenate(([INF], prev[:-1]))
        best = np.minimum(prev, diag).tolist()
        choice = np.where(prev <= diag, 1, 0).tolist()
        Ci = C[i].tolist()
        out, dd = [0.0] * n, [0] * n
        left = INF
        for j in range(n):
            b = best[j]
            if left < b:
                v, d = left, 2
            else:
                v, d = b, choice[j]
            v += Ci[j]
            out[j], dd[j], left = v, d, v
        D[i] = out
        dirs[i] = dd
    return D, dirs


def _backtrack(dirs, m, j_end):
    """Walk back from (m-1, j_end).  Returns (start col, entry col of last row, #cells)."""
    i, j = m - 1, j_end
    entry, cells = j, 1
    while i > 0:
        d = dirs[i, j]
        if d == 0:
            i -= 1
            j -= 1
        elif d == 1:
            i -= 1
        else:
            j -= 1
        cells += 1
        if i == m - 1:
            entry = j
    return j, entry, cells


def _overlap(a, b):
    inter = max(0.0, min(a.end_t, b.end_t) - max(a.start_t, b.start_t))
    return inter / max(1e-9, min(a.duration, b.duration))


def detect(template, stream, times, threshold, rom, min_amp=0.6,
           dur_range=(0.4, 2.5), tpl_duration=None, max_end_index=None):
    """Return a list of Detection (one per completed repetition), sorted by time."""
    m, n = len(template), len(stream)
    if n < m:
        return []
    fps = 1.0 / np.median(np.diff(times))
    tpl_dur = tpl_duration or (m - 1) / fps
    D, dirs = subsequence_dtw(template, stream)

    e = D[-1] / m                                   # cost curve used to locate the end
    order = max(2, int(0.1 * m))
    mf = minimum_filter1d(np.where(np.isfinite(e), e, 1e9), size=2 * order + 1,
                          mode="nearest")
    candidates = np.where(np.isfinite(e) & (e <= mf + 1e-12))[0]

    found = []
    for j in candidates:
        if max_end_index is not None and j > max_end_index:
            continue
        start, entry, cells = _backtrack(dirs, m, int(j))
        cost = D[-1, j] / cells
        if cost > threshold:
            continue
        dur = times[entry] - times[start]
        if dur <= 0 or not (dur_range[0] <= dur / tpl_dur <= dur_range[1]):
            continue
        # the movement must really finish back at the start pose (and begin there):
        # this stops a repetition that is still half-way from being counted early
        pose_tol = 0.6 * threshold
        if (np.sqrt(np.mean((stream[entry] - template[-1]) ** 2)) > pose_tol or
                np.sqrt(np.mean((stream[start] - template[0]) ** 2)) > pose_tol):
            continue
        seg = stream[start:j + 1]
        amp = float(np.mean(np.ptp(seg, axis=0) / np.maximum(rom, 1e-6)))
        if amp < min_amp:
            continue
        found.append(Detection(float(times[start]), float(times[entry]),
                               float(cost), amp))

    found.sort(key=lambda d: d.cost)                # keep best of overlapping matches
    kept = []
    for d in found:
        if all(_overlap(d, k) < 0.4 for k in kept):
            kept.append(d)
    kept.sort(key=lambda d: d.end_t)
    return kept

# """Compare two complete repetitions of a movement."""

# from math import dist, inf

# import numpy as np


# def _validate_sequence(sequence: np.ndarray, name: str) -> None:
#     if not isinstance(sequence, np.ndarray) or sequence.dtype != np.float32:
#         raise TypeError(f"{name} must be a float32 NumPy array")
#     if sequence.ndim != 2 or sequence.size == 0:
#         raise ValueError(f"{name} must be a non-empty 2D array")
#     if not all(np.isfinite(frame).all() for frame in sequence):
#         raise ValueError(f"{name} contains non-finite values")


# def calculate_dtw(reference: np.ndarray, patient: np.ndarray) -> float:
#     """Return mean Euclidean distance along the minimum-cost DTW path.

#     Rows are frames, with matching feature order and sampling rate in both
#     sequences. All features share one path from first to last frame.
#     """
#     _validate_sequence(reference, "reference")
#     _validate_sequence(patient, "patient")
#     if reference.shape[1] != patient.shape[1]:
#         raise ValueError("Sequences must have the same number of features")

#     # Tuple ordering minimizes total cost, then path length on ties.
#     previous = [(0.0, 0)] + [(inf, 0)] * len(patient)
#     for frame in reference:
#         current = [(inf, 0)]
#         for j, other in enumerate(patient, start=1):
#             cost, length = min(previous[j - 1], previous[j], current[j - 1])
#             current.append((cost + dist(frame, other), length + 1))
#         previous = current

#     cost, length = previous[-1]
#     return cost / length
