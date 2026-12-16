"""Step 5 - count repetitions (offline for whole videos, or live frame-by-frame)."""
import time
from collections import deque

import numpy as np

from .dtw import detect
from .features import build_features


def prepare(template, lm):
    """Features of a video, restricted to the columns the template uses."""
    names, X, t = build_features(lm, template.mode, template.fps)
    missing = [n for n in template.names if n not in names]
    if missing:
        raise ValueError(f"Features not visible enough in this video: {missing}")
    return X[:, [names.index(n) for n in template.names]], t


def count_offline(template, lm, threshold=None, min_amp=0.6, dur_range=(0.4, 2.5)):
    """Detect all completed repetitions in a finished recording."""
    X, t = prepare(template, lm)
    return detect(template.data, X, t, threshold or template.threshold, template.rom,
                  min_amp, dur_range, template.duration)


def _overlap(d, seg):
    s, e = seg
    inter = max(0.0, min(d.end_t, e) - max(d.start_t, s))
    return inter / max(1e-9, min(d.duration, e - s))


class LiveCounter:
    """Feed it one frame of landmarks at a time; it reports repetitions as they finish.

    Every `hop_s` seconds it re-runs the matching on a sliding window of the most
    recent frames and announces matches that ended at least `confirm_s` ago
    (the small delay is needed to be sure the movement has really finished).
    """

    def __init__(self, template, window_s=None, hop_s=0.2, confirm_s=0.4,
                 threshold=None, min_amp=0.6, dur_range=(0.4, 2.5)):
        self.tpl = template
        self.window_s = window_s or max(8.0, 4 * template.duration)
        self.hop_s, self.confirm_s = hop_s, confirm_s
        self.threshold = threshold or template.threshold
        self.min_amp, self.dur_range = min_amp, dur_range
        self.buf = deque()
        self.accepted = []          # (start, end) times already announced
        self._last_run = -1e9

    def update(self, lm2d, lm3d, vis, t):
        """Add one frame (lm2d may be None for 3D templates).  Returns newly completed repetitions."""
        self.buf.append((t, lm2d, lm3d, vis))
        while self.buf[0][0] < t - self.window_s:
            self.buf.popleft()
        if t - self._last_run < self.hop_s:
            return []
        self._last_run = t
        return self._run(t, self.confirm_s)

    def finish(self):
        """Call at the end of a recorded video to flush the last repetition."""
        if not self.buf:
            return []
        return self._run(self.buf[-1][0], 0.0)

    def _run(self, now, confirm_s):
        if len(self.buf) < 15:
            return []
        lm = dict(t=np.array([b[0] for b in self.buf]),
                  lm3d=np.stack([b[2] for b in self.buf]),
                  vis=np.stack([b[3] for b in self.buf]))
        if all(b[1] is not None for b in self.buf):     # 2D only exists for 2D templates
            lm["lm2d"] = np.stack([b[1] for b in self.buf])
        try:
            X, tg = prepare(self.tpl, lm)
        except (ValueError, IndexError):
            return []               # body not visible enough right now
        last = int(np.searchsorted(tg, now - confirm_s, side="right")) - 1
        dets = detect(self.tpl.data, X, tg, self.threshold, self.tpl.rom,
                      self.min_amp, self.dur_range, self.tpl.duration, max_end_index=last)
        new = []
        for d in dets:
            if all(abs(d.end_t - e) > 0.4 * self.tpl.duration and _overlap(d, (s, e)) < 0.5
                   for s, e in self.accepted):
                d.reported_t = now
                self.accepted.append((d.start_t, d.end_t))
                new.append(d)
        return new


def simulate_live(template, lm, **kwargs):
    """Replay a recording through LiveCounter.  Returns (detections, frames/second)."""
    counter = LiveCounter(template, **kwargs)
    dets = []
    tic = time.perf_counter()
    lm2d = lm.get("lm2d")                       # absent for skeletons coming from the app
    for i in range(len(lm["t"])):
        dets += counter.update(None if lm2d is None else lm2d[i], lm["lm3d"][i], lm["vis"][i],
                               lm["t"][i])
    dets += counter.finish()
    elapsed = max(time.perf_counter() - tic, 1e-9)
    return dets, len(lm["t"]) / elapsed
