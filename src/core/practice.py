"""Offline DTW on completed repetitions. Detection is independent of comparability."""

from .timing import measured, parameters
from dataclasses import dataclass
from math import exp

from .compare_recordings import interval_features
from .dtw import calculate_dtw
from .motion_tracker import MotionReference
from .pose_sequence import PoseSequence, extract_sequence


SQUAT_JOINTS = (23, 24, 25, 26, 27, 28)


@measured("prepare_reference")
def prepare_reference(routine, cancelled=None):
    path = routine.motion_template
    cached = path is not None and path.is_file()
    parameters(cached_template=cached, exercise=routine.exercise)
    if cached:
        sequence = PoseSequence.load(path)
    else:
        sequence = extract_sequence(routine.video_path, cancelled=cancelled)
    parameters(frames=len(sequence.timestamp_ms), duration_ms=int(sequence.timestamp_ms[-1]))
    if routine.exercise in ("auto", "other"):
        return MotionReference(sequence)
    return interval_features(sequence, None, SQUAT_JOINTS)


@dataclass(frozen=True)
class Assessment:
    distance: float | None
    reason: str = ""

    def matched(self, threshold):
        return self.distance is not None and self.distance <= threshold

    def score(self, threshold):
        """At the default limit, score 99 at 0.10 and spread 0.15 to 0.25 over 35 points."""
        if self.distance is None:
            return None
        ratio = self.distance / threshold
        if ratio <= 1:
            # Quadratic through (1/3, 99), (2/3, 74) and (1, 29).
            return min(100, round(104 + 15 * ratio - 90 * ratio ** 2))
        # Continue with the same slope at the limit and taper toward zero.
        return round(29 * exp(-(ratio - 1) * 165 / 29))


def encouragement(score, previous_best):
    if score is None:
        return "Good effort! Let's try again."
    if previous_best is None:
        return "Great start!"
    if score > previous_best:
        return "New best! Great effort!"
    if score == previous_best:
        return "Matched your best! Well done!"
    return rep_encouragement(score)


def rep_encouragement(score):
    if score is None:
        return "Good effort! Let's try again."
    if score >= 90:
        return "Excellent match!"
    if score >= 80:
        return "Nice work matching the demo!"
    return "Keep practicing at your own pace!"


@measured("assess")
def assess(reference, sequence):
    times = getattr(sequence, "times", None)
    if times is None:
        times = getattr(sequence, "timestamp_ms", ())
    if len(times):
        parameters(frames=len(times), span_ms=int(times[-1] - times[0]))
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
