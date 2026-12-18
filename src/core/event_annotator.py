"""Manual annotation on the same video clock as MotionTracker."""
from collections import deque
import csv
from contextlib import closing

import cv2

from .pose_sequence import video_frames


def annotate(video, path):
    from .event_eval import TRUTH, read, save

    rows = []
    if path.exists():
        read(path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = [(int(r["start_ms"]), r.get("turns_ms", ""), int(r["end_ms"]))
                    for r in csv.DictReader(stream)]
    marks = []
    title = "Completion events"
    playing = dirty = False
    message = "Space play | A/D step | S start T turn E end | U undo | W save | Q quit"
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(title, 900, 650)
    try:
        with closing(video_frames(video, max_width=800)) as frames:
            history = deque([next(frames)], maxlen=60)
            offset = 0
            while True:
                ms, frame, _ = history[-1-offset]
                view = cv2.copyMakeBorder(frame, 0, 88, 0, max(0, 740-frame.shape[1]),
                                          cv2.BORDER_CONSTANT)
                lines = [f"{ms} ms   Completed: {len(rows)}   Pending: {marks}",
                         "Space play | A/D step | S start T turn E end | U undo | W save | Q quit",
                         message]
                for i, line in enumerate(lines):
                    cv2.putText(view, line, (8, frame.shape[0]+22+26*i),
                                cv2.FONT_HERSHEY_SIMPLEX, .52, (255, 255, 255), 1, cv2.LINE_AA)
                cv2.imshow(title, view)
                key = cv2.waitKeyEx(30 if playing else 50)
                if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                    return
                if key == -1 and not playing:
                    continue
                if key == 32:
                    playing = not playing
                    continue
                playing = playing and key == -1
                if key in (ord("q"), 27):
                    if dirty or marks:
                        message = "Unsaved edits. W saves completed rows. X discards and exits."
                        continue
                    return
                if key == ord("x") and message.startswith("Unsaved"):
                    return
                message = ""
                if playing or key in (ord("d"), 2555904):
                    if offset:
                        offset -= 1
                    else:
                        item = next(frames, None)
                        if item is None:
                            playing = False
                            message = "End of video. W saves completed rows."
                        else:
                            history.append(item)
                elif key in (ord("a"), 2424832):
                    offset = min(offset+1, len(history)-1)
                elif key == ord("u"):
                    if marks:
                        marks.pop()
                    elif rows:
                        start, turns, _ = rows.pop()
                        marks = [start] + ([int(t) for t in turns.split(";")] if turns else [])
                        dirty = True
                elif key == ord("w"):
                    if marks:
                        message = "Finish with E or undo pending marks with U first."
                    else:
                        save(path, TRUTH, rows)
                        dirty = False
                        message = "Saved ground_truth.csv"
                elif key == ord("s") and not marks and (not rows or ms >= rows[-1][2]):
                    marks.append(ms)
                elif key in (ord("t"), ord("e")) and marks and ms > marks[-1]:
                    if key == ord("t"):
                        marks.append(ms)
                    else:
                        rows.append((marks[0], ";".join(map(str, marks[1:])), ms))
                        marks.clear()
                        dirty = True
                else:
                    message = "Mark S, optional T, then E in chronological order."
    finally:
        cv2.destroyAllWindows()
