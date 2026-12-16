"""High-level API for the screens.  No Qt code in here, so any page can call it.

Storage of routines belongs to the app (models.app_state.AppState: dataset/routine-<id>.mp4,
.json and the doctor's skeleton in .template), so this module only does the computing:

Patient:  evaluate_recording(...)    count repetitions in a recording and score them against
                                     a routine (match %, range, pace)
          evaluate_landmarks(...)    the same on skeleton data that is already loaded

Both are slow (pose estimation takes seconds to minutes), so from a page run them in a
background thread: see core.workers.TaskThread.  Example:

    template = state.routines[i].motion_template        # Path to the doctor's .template, or None
    self.task = TaskThread(evaluate_recording, template, video_path,
                           routine_name=routine.name, goal=10)
"""
from dataclasses import asdict, dataclass, field

import numpy as np

from .clips import save_repetition_clips
from .counter import count_offline
from .motion_io import load_cycle_template, load_landmarks


@dataclass
class RepResult:
    n: int
    completed_s: float        # when the repetition was finished (seconds in the recording)
    duration_s: float
    sync_pct: int             # how closely it matches the demonstration (0-100)
    range_pct: int            # range of motion relative to the demonstration
    clip: str = None          # saved clip of this repetition (if clips_dir was given)


@dataclass
class Evaluation:
    routine: str
    goal: int
    counted: int
    sync_pct: int             # mean match over counted repetitions
    range_pct: int
    session_s: float          # length of the recording
    avg_rep_s: float
    demo_rep_s: float
    pace_pct: int             # 100 = same pace as the demonstration
    reps: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def sync_percent(cost, threshold):
    """DTW cost -> match percentage: 100 = identical waveform, 50 = at the acceptance limit.

    A display heuristic, not a clinical score: confirm it with the team before showing it as one.
    """
    return int(round(100 * max(0.0, 1 - cost / (2 * threshold))))


def _summary(template, lm, dets, routine_name, goal, clips):
    reps = [RepResult(i, round(float(d.end_t), 1), round(float(d.duration), 1),
                      sync_percent(d.cost, template.threshold), int(round(100 * d.amp_ratio)),
                      clips[i - 1] if clips else None)
            for i, d in enumerate(dets, 1)]
    avg = float(np.mean([r.duration_s for r in reps])) if reps else 0.0

    def mean(key):
        return int(round(np.mean([getattr(r, key) for r in reps]))) if reps else 0

    return Evaluation(
        routine=routine_name, goal=int(goal), counted=len(reps),
        sync_pct=mean("sync_pct"), range_pct=mean("range_pct"),
        session_s=round(float(lm["t"][-1] - lm["t"][0]), 1), avg_rep_s=round(avg, 1),
        demo_rep_s=round(template.duration, 1),
        pace_pct=int(round(100 * template.duration / avg)) if avg else 0, reps=reps)


def evaluate_landmarks(template, lm, routine_name="", goal=10, min_amp=0.6, threshold=None):
    """Count and score the repetitions in loaded skeleton data.  Returns (Evaluation, detections)."""
    dets = count_offline(template, lm, threshold, min_amp)
    return _summary(template, lm, dets, routine_name, goal, None), dets


def evaluate_recording(motion_template, video_path, routine_name="", goal=10, clips_dir=None,
                       min_amp=0.6):
    """Count and score the repetitions in a patient's recording.

    motion_template: the routine's saved skeleton (``Routine.motion_template``), a
        demonstration video, or a saved cycle Template.  Routines registered as "Video only"
        have no skeleton and cannot be scored: raise ValueError for them.
    clips_dir: if given, every counted repetition is also saved there as its own clip.
    """
    if motion_template is None:
        raise ValueError("This routine has no saved skeleton (Video only); register it again.")
    template = load_cycle_template(motion_template)
    lm = load_landmarks(video_path)
    dets = count_offline(template, lm, None, min_amp)
    clips = save_repetition_clips(video_path, dets, clips_dir) if clips_dir and dets else []
    return _summary(template, lm, dets, routine_name, goal, clips)
