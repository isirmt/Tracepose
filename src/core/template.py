"""Step 3 - register an exercise from a demonstration video.

The demonstration has the trainer repeat the exercise several times.  We
  1. compute all features and keep the few that move the most (this also
     picks the correct arm/leg automatically),
  2. cut the signal into cycles at the start pose (or use a manual
     --cycle START END that you choose),
  3. keep the most typical cycle as the one-cycle template.
"""
from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks

from .features import build_features, landmarks_from_sequence


@dataclass
class Template:
    names: list            # feature names used (in column order)
    data: np.ndarray       # (m, F) one cycle
    fps: float             # frame rate the data was resampled to
    mode: str              # "2d" or "3d"
    rom: np.ndarray        # (F,) range of motion of each feature in the template
    threshold: float       # default DTW cost threshold
    start_pose: str        # "min" or "max" of the primary feature

    @property
    def duration(self):
        return (len(self.data) - 1) / self.fps

    def save(self, path):
        np.savez(path, names=np.array(self.names), data=self.data, fps=self.fps,
                 mode=self.mode, rom=self.rom, threshold=self.threshold,
                 start_pose=self.start_pose)

    @staticmethod
    def load(path):
        d = np.load(path)
        return Template(names=[str(n) for n in d["names"]], data=d["data"],
                        fps=float(d["fps"]), mode=str(d["mode"]), rom=d["rom"],
                        threshold=float(d["threshold"]),
                        start_pose=str(d["start_pose"]))


def select_features(names, X, k=2, min_range=0.2, max_corr=0.95):
    """Pick the k features with the largest range of motion (skipping duplicates)."""
    rng = np.percentile(X, 95, axis=0) - np.percentile(X, 5, axis=0)
    chosen = []
    for i in np.argsort(-rng):
        if rng[i] < min_range:
            break
        if all(abs(np.corrcoef(X[:, i], X[:, j])[0, 1]) < max_corr for j in chosen):
            chosen.append(int(i))
        if len(chosen) == k:
            break
    if not chosen:
        raise ValueError("No feature moves enough in the demonstration video. "
                         "Check that the person is visible, or pick features by hand.")
    return chosen


def segment_cycles(x, fps, start_pose="auto"):
    """Boundaries of cycles = repeated visits to the start pose of signal x."""
    lo, hi = np.percentile(x, [5, 95])
    rng = hi - lo
    if start_pose == "auto":
        head = np.median(x[:max(3, int(0.5 * fps))])
        start_pose = "min" if abs(head - lo) <= abs(head - hi) else "max"
    sig = -x if start_pose == "min" else x
    padded = np.concatenate([[sig.min() - 1.0], sig, [sig.min() - 1.0]])
    peaks, _ = find_peaks(padded, prominence=0.4 * rng,
                          distance=max(1, int(0.8 * fps)))
    peaks = peaks - 1
    return peaks[(peaks >= 0) & (peaks < len(x))], start_pose


def trim_range(seg, frac=0.08):
    """Indices (a, b) that remove still 'rest' frames at both ends of a cycle.

    A frame counts as still while ALL features are within `frac` of their own
    range of motion from the first (or last) frame.
    """
    rng = np.maximum(np.ptp(seg, axis=0), 1e-6)
    d0 = (np.abs(seg - seg[0]) > frac * rng).any(axis=1)
    d1 = (np.abs(seg - seg[-1]) > frac * rng).any(axis=1)
    a = max(0, int(np.argmax(d0)) - 1) if d0.any() else 0
    b = min(len(seg) - 1, int(np.where(d1)[0][-1]) + 1) if d1.any() else len(seg) - 1
    return a, b


def register(lm, mode="3d", k=2, fps=15.0, cycle=None, start_pose="auto",
             features=None, threshold=None):
    """Build a Template from demonstration landmarks.  Returns (Template, info)."""
    names, X, t = build_features(lm, mode, fps)
    idx = [names.index(f) for f in features] if features else select_features(names, X, k)
    Xs = X[:, idx]
    sel = [names[i] for i in idx]
    info = dict(t=t, X=Xs, names=sel, bounds=None)

    if cycle is not None:                       # manual: seconds from video start
        i0 = int(np.searchsorted(t, t[0] + cycle[0]))
        i1 = int(np.searchsorted(t, t[0] + cycle[1]))
        sp = start_pose if start_pose != "auto" else "min"
    else:
        prim = Xs[:, 0]
        bounds, sp = segment_cycles(prim, fps, start_pose)
        info["bounds"] = bounds
        rng = np.percentile(prim, 95) - np.percentile(prim, 5)
        cycles = [(a, b) for a, b in zip(bounds[:-1], bounds[1:])
                  if np.ptp(prim[a:b + 1]) >= 0.6 * rng]
        if not cycles:
            raise ValueError("Could not find complete repetitions in the demo video. "
                             "Use --cycle START END (seconds) to mark one by hand, "
                             "or try --start-pose min/max.")
        durs = np.array([b - a for a, b in cycles])
        i0, i1 = cycles[int(np.argmin(np.abs(durs - np.median(durs))))]

    a, b = trim_range(Xs[i0:i1 + 1])
    i0, i1 = i0 + a, i0 + b
    data = Xs[i0:i1 + 1].copy()
    info["cycle"] = (i0, i1)
    rom = np.ptp(data, axis=0)
    if threshold is None:
        threshold = max(0.05, 0.3 * float(np.mean(rom)))
    return Template(sel, data, fps, mode, rom, float(threshold), sp), info


def register_sequence(sequence, **kwargs):
    """Build a Template from a doctor's `PoseSequence` (the routine's .template file).
    Returns (Template, info) exactly like register().

    The doctor's clip may hold several repetitions (cut automatically at the start pose)
    or just one: the handoff trims to one repetition, which cannot be segmented, so in
    that case the whole clip is used as the cycle.  Extra keyword arguments go to
    register() (k, fps, features, threshold ...).  Always 3D: the app has no 2D data.
    """
    lm = landmarks_from_sequence(sequence)
    kwargs.setdefault("mode", "3d")
    try:
        return register(lm, **kwargs)
    except ValueError as automatic:
        length = float(lm["t"][-1] - lm["t"][0])
        try:
            return register(lm, cycle=(0.0, length), **kwargs)
        except ValueError:
            raise automatic from None
