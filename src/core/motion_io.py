"""Load skeletons and learned templates from the files the app produces.

Everything here accepts the same kinds of path, so the counting / evaluation code does not
care where its data came from:

  * a video file (.mp4 ...)             -> skeleton extracted with pose_sequence.extract_sequence
  * a routine ``.template`` file         -> the doctor's saved PoseSequence (see docs/dtw-skeleton.md)
  * a ``*.pose.npz`` cache               -> a PoseSequence saved by load_sequence(..., cache=True)
  * a cycle-template ``.npz``            -> a core.template.Template saved with Template.save()
"""
from pathlib import Path

import numpy as np

from .features import landmarks_from_sequence
from .template import Template, register_sequence

VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm"}


def _kind(path):
    """'video', 'sequence' (PoseSequence archive) or 'cycle' (Template archive)."""
    if path.suffix.lower() in VIDEO_EXT:
        return "video"
    try:
        with np.load(path, allow_pickle=False) as data:
            keys = set(data.files)
    except (OSError, ValueError) as error:
        raise ValueError(f"{path.name} is neither a video nor a saved skeleton: {error}") from None
    if {"pose", "timestamp_ms", "valid"} <= keys:
        return "sequence"
    if {"names", "data", "rom"} <= keys:
        return "cycle"
    raise ValueError(f"{path.name} is not a PoseSequence or a cycle template")


def load_sequence(path, cache=False):
    """PoseSequence from a video or a saved sequence.

    cache=True stores the skeleton of a video next to it as ``<name>.pose.npz`` so that the
    slow pose estimation only runs once per video.
    """
    from .pose_sequence import PoseSequence, extract_sequence   # imports mediapipe

    path = Path(path)
    kind = _kind(path)
    if kind == "sequence":
        return PoseSequence.load(path)
    if kind == "cycle":
        raise ValueError(f"{path.name} is a cycle template, not a recording")
    saved = path.with_suffix(".pose.npz")
    if cache and saved.is_file() and saved.stat().st_mtime >= path.stat().st_mtime:
        return PoseSequence.load(saved)
    sequence = extract_sequence(path)
    if cache:
        saved.write_bytes(sequence.to_bytes())
    return sequence


def load_landmarks(path, cache=False):
    """Landmark dict (lm3d, vis, t) for a video or saved sequence."""
    return landmarks_from_sequence(load_sequence(path, cache))


def load_cycle_template(path):
    """One-cycle DTW Template from a routine .template, a demonstration video or a saved Template."""
    path = Path(path)
    if _kind(path) == "cycle":
        return Template.load(str(path))
    return register_sequence(load_sequence(path))[0]
