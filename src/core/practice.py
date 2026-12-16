"""Offline DTW on completed repetitions. Detection is independent of comparability."""

from dataclasses import dataclass

from .compare_recordings import interval_features
from .dtw import calculate_dtw
from .motion_tracker import MotionReference
from .pose_sequence import PoseSequence, extract_sequence


SQUAT_JOINTS = (23, 24, 25, 26, 27, 28)


def prepare_reference(routine, cancelled=None):
    path = routine.motion_template
    if path is not None and path.is_file():
        sequence = PoseSequence.load(path)
    else:
        sequence = extract_sequence(routine.video_path, cancelled=cancelled)
    if routine.exercise in ("auto", "other"):
        return MotionReference(sequence)
    return interval_features(sequence, None, SQUAT_JOINTS)


@dataclass(frozen=True)
class Assessment:
    distance: float | None
    reason: str = ""

    def matched(self, threshold):
        return self.distance is not None and self.distance <= threshold


def assess(reference, sequence):
    try:
        if isinstance(reference, MotionReference):
            distance, count = reference.compare(sequence)
            total = len(reference.joints)
            note = f"Used {count} of {total} joints due to tracking gaps" if count < total else ""
            return Assessment(distance, note)
        patient = interval_features(sequence, None, SQUAT_JOINTS)
    except ValueError as error:
        return Assessment(None, str(error))
    return Assessment(calculate_dtw(reference, patient))


@dataclass(frozen=True)
class Summary:
    matched: int
    missed: int
    unavailable: int

    @property
    def rate(self):
        evaluated = self.matched + self.missed
        return self.matched / evaluated if evaluated else None


def summarize(results, threshold):
    matched = sum(result.matched(threshold) for result in results)
    unavailable = sum(result.distance is None for result in results)
    return Summary(matched, len(results) - matched - unavailable, unavailable)
