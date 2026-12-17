"""Explain why a saved routine cannot be used for patient practice."""

from core.motion_profile import PROFILE_VERSION
from core.pose_sequence import PoseSequence


def routine_problem(routine, clips):
    if not clips:
        return "No repetition videos are available for this routine."
    template = routine.motion_template
    if template is None or not template.is_file():
        return "Motion data is missing. Record the whole body, including both feet, and register again."
    try:
        sequence = PoseSequence.load(template)
    except Exception:
        return "Motion data cannot be read. Please register the routine again."
    if routine.exercise in ("auto", "other"):
        profile = sequence.metadata.get("motion_profile")
        if (isinstance(profile, dict) and profile.get("version") == PROFILE_VERSION
                and profile.get("status") == "unavailable"):
            return f"Motion data cannot be used: {profile.get('reason', 'No valid movement found.')}"
    return None
