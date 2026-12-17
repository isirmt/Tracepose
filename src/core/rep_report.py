"""Save a CSV report when a routine is registered."""
import csv
import re
from datetime import datetime
from io import BytesIO

import numpy as np

from .pose_sequence import PoseSequence
from .rep_average import ANGLES, _angles, _dtw, _resample


def save_report(directory, routine_id, name, template, rep_files):
    """Write dataset/csv/<name>_<date>_<time>_<id>.csv and return its path."""
    average = PoseSequence.load(BytesIO(template))
    target = _resample(average.timestamp_ms, average.motion_vectors())
    rows = []
    for file in rep_files:
        rep = PoseSequence.load(file)
        angles = np.ma.masked_invalid(_angles(rep.pose)).mean(axis=0).filled(np.nan)
        distance = _dtw(_resample(rep.timestamp_ms, rep.motion_vectors()), target)[0]
        rows.append([file.stem, rep.timestamp_ms[-1] / 1000, distance, *angles])
    values = np.ma.masked_invalid([row[1:] for row in rows])
    overall = ["all reps", *values.mean(axis=0).filled(np.nan)]

    now = datetime.now()
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:60]  # not allowed on Windows
    folder = directory / "csv"
    folder.mkdir(parents=True, exist_ok=True)
    # The ID at the end makes the name unique and lets deletion find the file.
    path = folder / f"{safe}_{now:%Y-%m-%d_%H-%M-%S}_{routine_id[:8]}.csv"

    # utf-8-sig lets Excel read Thai or Japanese exercise names.
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerows([
            ["exercise", name],
            ["registered", f"{now:%Y-%m-%d %H:%M:%S}"],
            ["number_of_reps", len(rows)],
            ["best_match", min(rows, key=lambda row: row[2])[0]],
            [],
            ["rep", "duration_s", "difference", *ANGLES],
            *rows,
            overall,
        ])
    return path