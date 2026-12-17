"""Compare each repetition of the newest averaged routine with the average."""
import csv
import filecmp
import json
import re
from pathlib import Path

import numpy as np

from core.pose_sequence import PoseSequence
from core.rep_average import ANGLES, _angles, _dtw, _resample

DATASET = Path(__file__).resolve().parents[1] / "dataset"


def find_reps():
    """Newest routine whose video is a copy of one of its saved reps."""
    for video in sorted(DATASET.glob("routine-*.mp4"), key=lambda f: f.stat().st_mtime, reverse=True):
        for clip in DATASET.glob("reps/*/rep*.mp4"):
            if video.with_suffix(".template").is_file() and filecmp.cmp(video, clip, shallow=False):
                files = sorted(clip.parent.glob("rep*.template"), key=lambda f: int(f.stem[3:]))
                if len(files) > 1:
                    return video, files
    raise SystemExit("No averaged routine found. Register one with at least 2 reps.")


video, files = find_reps()
name = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))["name"]
average = PoseSequence.load(video.with_suffix(".template"))
target = _resample(average.timestamp_ms, average.motion_vectors())

rows = []
for file in files:
    rep = PoseSequence.load(file)
    angles = np.ma.masked_invalid(_angles(rep.pose)).mean(axis=0).filled(np.nan)
    distance = _dtw(_resample(rep.timestamp_ms, rep.motion_vectors()), target)[0]
    rows.append([file.stem, rep.timestamp_ms[-1] / 1000, distance, *angles])

values = np.ma.masked_invalid([row[1:] for row in rows])
overall = ["all reps", *values.mean(axis=0).filled(np.nan)]
best = min(rows, key=lambda row: row[2])[0]
header = ["rep", "duration_s", "difference", *ANGLES]

print(f"Routine: {name}\n")
print(f"{'':16}" + "".join(f"{row[0]:>10}" for row in [*rows, overall]))
for i, label in enumerate(header[1:], start=1):
    print(f"{label:16}" + "".join(f"{row[i]:10.3f}" for row in [*rows, overall]))
print(f"\nBest match to the average: {best} (smallest difference)")

safe = re.sub(r'[<>:"/\\|?*]', "_", name)  # characters Windows does not allow
# The short ID keeps two routines with the same name apart.
output = DATASET / f"{safe}_{video.stem.removeprefix('routine-')[:6]}.csv"
try:
    with output.open("w", newline="", encoding="utf-8") as file:
        csv.writer(file).writerows([header, *rows, overall])
except PermissionError:
    raise SystemExit(f"Cannot save {output.name}. Close it in Excel, then run this again.")
print(f"Saved to {output}")