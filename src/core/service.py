"""High-level API for the screens.  No Qt code in here, so any page can call it.

Doctor :  RoutineStore.create(...)      learn an exercise from a demonstration video
          RoutineStore.list()/get()/delete()/video_path()
Patient:  evaluate_recording(...)       count repetitions in a recording and score
                                        them against a routine (match %, range, pace)

These calls are slow (pose estimation takes seconds to minutes), so from a page run
them in a background thread: see core.workers.TaskThread.
"""
import json
import shutil
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .clips import save_repetition_clips, trim_clip
from .counter import count_offline
from .pose import extract_landmarks
from .template import Template, register

# <repo>/data/routines  (git-ignored)
DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "data" / "routines"


@dataclass
class Routine:
    id: str
    name: str
    goal: int                 # repetitions per session, set by the doctor
    note: str                 # instructions shown to the patient
    video: str                # file name of the demonstration video inside the store
    created: float
    features: list            # body features the exercise is recognised by
    cycle_s: float            # duration of one repetition in the demonstration


class RoutineStore:
    """Folder on disk holding the doctors' routines (video + learned template)."""

    def __init__(self, root=None):
        self.root = Path(root or DEFAULT_ROOT)
        self.root.mkdir(parents=True, exist_ok=True)

    def create(self, name, video_path, goal=10, note="", start_s=None, end_s=None,
               mode="3d", on_status=None):
        """Learn an exercise from a demonstration video and store it as a routine.

        start_s / end_s (optional): use only this part of the video (seconds); the
        trimmed clip is what gets stored.  Raises ValueError/IOError with a readable
        message if the exercise cannot be learned from the video.
        """
        say = on_status or (lambda _msg: None)
        rid = uuid.uuid4().hex[:8]
        src = Path(video_path)
        if not src.exists():
            raise IOError(f"Video not found: {src}")
        if start_s is not None and end_s is not None:
            say("Trimming the video...")
            dest = self.root / f"{rid}.mp4"
            trim_clip(str(src), start_s, end_s, str(dest))
        else:
            dest = self.root / f"{rid}{src.suffix.lower() or '.mp4'}"
            shutil.copy2(src, dest)
        try:
            say("Extracting the skeleton...")
            lm = extract_landmarks(str(dest), str(self.root / f"{rid}_pose.npz"),
                                   progress=False)
            say("Learning the exercise...")
            tpl, _ = register(lm, mode=mode)
        except Exception:
            self._remove_files(rid, dest.name)
            raise
        tpl.save(str(self.root / f"{rid}.npz"))
        routine = Routine(rid, name.strip(), int(goal), note.strip(), dest.name,
                          time.time(), list(tpl.names), round(tpl.duration, 2))
        (self.root / f"{rid}.json").write_text(json.dumps(asdict(routine)), encoding="utf-8")
        return routine

    def list(self):
        items = [Routine(**json.loads(p.read_text(encoding="utf-8")))
                 for p in self.root.glob("*.json")]
        return sorted(items, key=lambda r: -r.created)

    def get(self, rid):
        path = self.root / f"{rid}.json"
        if not path.exists():
            raise KeyError(f"No routine with id {rid}")
        return Routine(**json.loads(path.read_text(encoding="utf-8")))

    def video_path(self, rid):
        return str(self.root / self.get(rid).video)

    def template(self, rid):
        return Template.load(str(self.root / f"{rid}.npz"))

    def delete(self, rid):
        self._remove_files(rid, self.get(rid).video)

    def _remove_files(self, rid, video_name):
        for name in (video_name, f"{rid}.json", f"{rid}.npz", f"{rid}_pose.npz"):
            (self.root / name).unlink(missing_ok=True)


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
    """DTW cost -> match percentage: 100 = identical waveform, 50 = at the acceptance limit."""
    return int(round(100 * max(0.0, 1 - cost / (2 * threshold))))


def evaluate_recording(store, routine_id, video_path, duration_s=None, clips_dir=None,
                       min_amp=0.6):
    """Count and score the repetitions in a patient's recording.

    duration_s: real length of the recording; give it for recordings without a reliable
        frame rate (browser/Qt recordings).  clips_dir: if given, every counted
        repetition is also saved there as its own clip.
    """
    routine = store.get(routine_id)
    tpl = store.template(routine_id)
    with tempfile.TemporaryDirectory() as tmp:
        lm = extract_landmarks(video_path, str(Path(tmp) / "pose.npz"), progress=False,
                               duration_s=duration_s)
    dets = count_offline(tpl, lm, min_amp=min_amp)
    clips = save_repetition_clips(video_path, dets, clips_dir) if clips_dir else []
    reps = [RepResult(i, round(float(d.end_t), 1), round(float(d.duration), 1),
                      sync_percent(d.cost, tpl.threshold), int(round(100 * d.amp_ratio)),
                      clips[i - 1] if clips else None)
            for i, d in enumerate(dets, 1)]
    avg = float(np.mean([r.duration_s for r in reps])) if reps else 0.0
    mean = lambda key: int(round(np.mean([getattr(r, key) for r in reps]))) if reps else 0  # noqa: E731
    return Evaluation(
        routine=routine.name, goal=routine.goal, counted=len(reps),
        sync_pct=mean("sync_pct"), range_pct=mean("range_pct"),
        session_s=round(float(lm["t"][-1] - lm["t"][0]), 1), avg_rep_s=round(avg, 1),
        demo_rep_s=round(tpl.duration, 1),
        pace_pct=int(round(100 * tpl.duration / avg)) if avg else 0, reps=reps)
