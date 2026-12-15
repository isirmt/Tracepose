from dataclasses import dataclass

import numpy as np
from scipy.ndimage import minimum_filter1d

INF = float("inf")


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
