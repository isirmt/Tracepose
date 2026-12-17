"""Shared registration draft and published routines."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from PyQt6.QtCore import QObject, QStandardPaths, pyqtSignal


DEFAULT_REPS = 10
DEFAULT_THRESHOLD = 0.30


@dataclass
class Registration:
    name: str = ""
    recording: Path | None = None
    from_file: bool = False  # True when the video was opened from disk instead of recorded
    start_ms: int = 0
    end_ms: int = 0
    live_counts: tuple[int, int, int, int] | None = None
    exercise: str = "auto"
    target_reps: int = DEFAULT_REPS
    dtw_threshold: float = DEFAULT_THRESHOLD


@dataclass(frozen=True)
class Routine:
    routine_id: str
    name: str
    video_path: Path
    motion_template: Path | None = None
    live_counts: tuple[int, int, int, int] | None = None
    exercise: str | None = None  # Older registrations did not specify a movement.
    target_reps: int = DEFAULT_REPS
    dtw_threshold: float = DEFAULT_THRESHOLD

    def __post_init__(self):
        if self.exercise not in (None, "squat", "other", "auto"):
            raise ValueError("Unknown exercise type")
        if type(self.target_reps) is not int or not 1 <= self.target_reps <= 100:
            raise ValueError("Target must be between 1 and 100 repetitions")
        if type(self.dtw_threshold) not in (int, float) or not 0 < self.dtw_threshold <= 10:
            raise ValueError("Invalid DTW threshold")


class AppState(QObject):
    routines_changed = pyqtSignal()

    def __init__(self, directory: Path | None = None) -> None:
        super().__init__()
        root = Path(__file__).resolve().parents[2]
        self.directory = directory or root / "dataset"
        self.registration = Registration()
        self._routines = {}
        self.load_errors = []
        if directory is None:
            legacy = Path(QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppLocalDataLocation
            )) / "routines"
            self._load(legacy, "*.json")
            self._load(root, "routine-*.json")
        self._load(self.directory, "routine-*.json")

    def _load(self, directory: Path, pattern: str) -> None:
        for file in directory.glob(pattern):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                video = file.with_suffix(".mp4")
                if not video.is_file() or not isinstance(data["name"], str):
                    raise ValueError("Invalid routine or missing video")
                template = file.with_suffix(".template") if data.get("template") else None
                routine_id = file.stem.removeprefix("routine-")
                counts = data.get("live_counts")
                if isinstance(counts, list) and len(counts) == 4 and all(type(n) is int for n in counts):
                    counts = tuple(counts)
                else:
                    counts = None
                self._routines[routine_id] = Routine(
                    routine_id, data["name"], video, template, counts, data.get("exercise"),
                    data.get("target_reps", DEFAULT_REPS), data.get("dtw_threshold", DEFAULT_THRESHOLD),
                )
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.load_errors.append(f"{file.name}: {error}")

    @property
    def routines(self) -> tuple[Routine, ...]:
        return tuple(self._routines.values())

    def begin_registration(self) -> None:
        self.registration = Registration()

    def new_clip_path(self) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        return self.directory / f"routine-{uuid4().hex}.mp4"

    def publish(self, video: Path, template: bytes | None = None) -> None:
        draft = self.registration
        if not draft.name.strip() or video.stat().st_size == 0:
            raise ValueError("Missing routine name or empty clip")
        metadata = video.with_suffix(".json")
        features = video.with_suffix(".template") if template is not None else None
        routine_id = video.stem.removeprefix("routine-")
        routine = Routine(routine_id, draft.name, video, features, draft.live_counts,
                          draft.exercise, draft.target_reps, draft.dtw_threshold)
        payload = {"name": draft.name, "template": features is not None,
                   "exercise": draft.exercise, "target_reps": draft.target_reps,
                   "dtw_threshold": draft.dtw_threshold}
        if draft.live_counts:
            payload["live_counts"] = draft.live_counts
        pending = metadata.with_suffix(".tmp")
        try:
            if features:
                features.write_bytes(template)
            pending.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            pending.replace(metadata)
        except OSError:
            if features:
                features.unlink(missing_ok=True)
            pending.unlink(missing_ok=True)
            raise
        self._routines[routine_id] = routine
        self.begin_registration()
        self.routines_changed.emit()

    def delete_routine(self, routine_id: str) -> None:
        routine = self._routines[routine_id]
        # CSV first: if Excel has it open, the error stops before anything else is deleted.
        folder = routine.video_path.parent / "csv"
        for report in folder.glob(f"*_{routine_id[:8]}.csv"):
            report.unlink(missing_ok=True)
        reps = routine.video_path.parent / "reps" / routine_id
        if reps.is_dir():
            shutil.rmtree(reps)
        if routine.motion_template:
            routine.motion_template.unlink(missing_ok=True)
        routine.video_path.unlink(missing_ok=True)
        try:
            routine.video_path.with_suffix(".json").unlink(missing_ok=True)
        finally:
            del self._routines[routine_id]
            self.routines_changed.emit()
