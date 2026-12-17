"""Live repetition counting from a camera (or from a video file, for testing).

  LiveSession  - no UI. Feed it camera frames; it tells you when a repetition is done.
  LiveWorker   - QThread for a page: reads the camera and emits Qt signals.
  run_preview  - stand-alone window like the example screen ("7 / 10 reps").

Stand-alone preview (run from the `src` folder):

    python -m core.live --template ..\\dataset\\routine-ID.template --goal 10    (webcam)
    python -m core.live --routine ID                                           (a registered routine)
    python -m core.live --routine ID --source patient.mp4                      (a video file)

Rules from the project brief: counting STOPS at the doctor's goal ("please rest"), and a
repetition faster than --min-rep-s gets a "slow down" message instead of praise.

From a page (the page only connects signals, it does not touch the camera itself):

    from core.live import LiveWorker
    self.worker = LiveWorker(template, source=0, goal=10)      # keep a reference!
    self.worker.frame_ready.connect(self.show_frame)           # QImage for a QLabel
    self.worker.rep_counted.connect(self.on_rep)               # (count, goal, RepEvent)
    self.worker.goal_reached.connect(self.on_goal)
    self.worker.failed.connect(self.on_error)                  # readable message
    self.worker.start()   ...   self.worker.stop()

NOTE: the camera can only be opened by one thing at a time. Close the Qt camera preview
(register_camera_page) before starting a LiveWorker on the same camera.
"""
import argparse
import csv
import os
import time
from dataclasses import dataclass

import numpy as np

from .counter import LiveCounter
from .features import embed_joints

JOINTS = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]   # same joints as the saved skeletons


@dataclass
class RepEvent:
    n: int                  # repetition number (1, 2, 3 ...)
    completed_s: float      # when it was completed
    duration_s: float
    too_fast: bool          # faster than the doctor's minimum time per repetition
    goal_reached: bool      # this repetition reached the prescribed goal


class FramePose:
    """MediaPipe pose for one frame at a time, normalised exactly like the doctor's .template.

    process(frame_bgr, ts_ms) -> (pose (12, 3) with NaN for untracked joints,
                                  confidence (12,), points {joint id: (x, y)} as image fractions)
    Any object with this process() and a close() can stand in (the tests use a fake).
    """

    def __init__(self):
        from .mediapipe_skeleton_extractor import video_detector
        self._detector = video_detector()
        self._last_ms = -1

    def process(self, frame_bgr, ts_ms):
        import cv2
        from .mediapipe_skeleton_extractor import detect_rgb, image_joints
        from .pose_sequence import pose_frame
        ts_ms = max(int(ts_ms), self._last_ms + 1)      # MediaPipe needs strictly rising times
        self._last_ms = ts_ms
        result = detect_rgb(self._detector, cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB), ts_ms)
        pose, confidence = pose_frame(result)
        return pose, confidence, image_joints(result)

    def close(self):
        self._detector.close()


class LiveSession:
    """Counts repetitions frame by frame.  No UI and no camera code in here."""

    def __init__(self, template, goal=10, min_rep_s=1.5, pose=None, **counter_kwargs):
        self.goal, self.min_rep_s = int(goal), float(min_rep_s)
        self._counter = LiveCounter(template, **counter_kwargs)
        self._pose = pose or FramePose()
        self.reps = []               # one Detection per counted repetition
        self.last_points = {}        # {joint id: (x, y)} image fractions in the last frame

    @property
    def count(self):
        return len(self.reps)

    @property
    def to_go(self):
        return max(0, self.goal - self.count)

    @property
    def goal_reached(self):
        return self.count >= self.goal

    def process_frame(self, frame_bgr, t):
        """frame_bgr: OpenCV image; t: time in seconds.  Returns new RepEvents (usually none)."""
        pose, confidence, self.last_points = self._pose.process(frame_bgr, t * 1000.0)
        if self.goal_reached:        # never count beyond the doctor's goal
            return []
        valid = np.isfinite(pose).all(axis=1)
        lm3d, vis = embed_joints(pose, confidence, valid, JOINTS)
        return self._events(self._counter.update(None, lm3d, vis, t))

    def finish(self):
        """Call at the end of a video file to flush the last repetition."""
        return [] if self.goal_reached else self._events(self._counter.finish())

    def _events(self, detections):
        events = []
        for d in detections:
            if self.goal_reached:
                break
            self.reps.append(d)
            events.append(RepEvent(self.count, round(float(d.end_t), 2),
                                   round(float(d.duration), 2), d.duration < self.min_rep_s,
                                   self.goal_reached))
        return events

    def close(self):
        self._pose.close()


def open_capture(cv2, source):
    """Camera index (int or "0") or video file path -> cv2.VideoCapture."""
    if isinstance(source, int) or str(source).isdigit():
        idx = int(source)
        return cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(idx)
    return cv2.VideoCapture(str(source))


def is_camera(source):
    return isinstance(source, int) or str(source).isdigit()


def draw_joints(cv2, frame, points):
    h, w = frame.shape[:2]
    for x, y in points.values():
        cv2.circle(frame, (int(x * w), int(y * h)), 5, (0, 255, 0), -1)


# ----------------------------------------------------------------------------- Qt worker
try:
    from PyQt6.QtCore import QThread, pyqtSignal
    from PyQt6.QtGui import QImage
except ImportError:      # the stand-alone preview works without Qt
    QThread = None

if QThread is not None:
    class LiveWorker(QThread):
        frame_ready = pyqtSignal(QImage)        # picture with the skeleton drawn on it
        rep_counted = pyqtSignal(int, int, object)   # count, goal, RepEvent
        goal_reached = pyqtSignal()
        failed = pyqtSignal(str)

        def __init__(self, template, source=0, goal=10, min_rep_s=1.5, mirror=True,
                     parent=None):
            super().__init__(parent)
            self.template, self.source, self.goal = template, source, goal
            self.min_rep_s, self.mirror = min_rep_s, mirror
            self._stop = False

        def stop(self):
            self._stop = True
            self.wait(5000)

        def run(self):
            import cv2
            try:
                cap = open_capture(cv2, self.source)
                if not cap.isOpened():
                    raise IOError("Cannot open the camera or video. Is another program "
                                  "(or the camera preview) using it?")
                session = LiveSession(self.template, self.goal, self.min_rep_s)
            except Exception as e:
                self.failed.emit(str(e))
                return
            cam = is_camera(self.source)
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            t0, i = time.time(), 0
            try:
                while not self._stop:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    t = (time.time() - t0) if cam else i / fps
                    i += 1
                    for ev in session.process_frame(frame, t):
                        self.rep_counted.emit(session.count, session.goal, ev)
                        if ev.goal_reached:
                            self.goal_reached.emit()
                    draw_joints(cv2, frame, session.last_points)
                    if self.mirror and cam:
                        frame = cv2.flip(frame, 1)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    h, w = rgb.shape[:2]
                    self.frame_ready.emit(
                        QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy())
                if not cam:
                    for ev in session.finish():
                        self.rep_counted.emit(session.count, session.goal, ev)
                        if ev.goal_reached:
                            self.goal_reached.emit()
            except Exception as e:
                self.failed.emit(str(e))
            finally:
                cap.release()
                session.close()


# ----------------------------------------------------------------------- stand-alone window
def _sound(kind):
    try:
        import winsound
        alias = "SystemAsterisk" if kind == "rep" else "SystemExclamation"
        winsound.PlaySound(alias, winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception:
        print("\a", end="", flush=True)


def draw_hud(cv2, frame, done, goal, banner, color):
    h, w = frame.shape[:2]
    s = h / 720.0
    cv2.rectangle(frame, (0, 0), (w, int(120 * s)), (40, 30, 20), -1)
    cv2.putText(frame, f"{done} / {goal} reps", (int(20 * s), int(60 * s)),
                cv2.FONT_HERSHEY_SIMPLEX, 1.6 * s, (255, 255, 255), max(2, int(3 * s)))
    cv2.putText(frame, f"{max(0, goal - done)} to go", (int(20 * s), int(100 * s)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8 * s, (200, 220, 200), max(1, int(2 * s)))
    x0, x1, y0, y1 = int(w * 0.55), int(w - 20 * s), int(45 * s), int(75 * s)
    cv2.rectangle(frame, (x0, y0), (x1, y1), (90, 80, 70), -1)
    cv2.rectangle(frame, (x0, y0), (x0 + int((x1 - x0) * min(1.0, done / max(goal, 1))), y1),
                  (190, 200, 90), -1)
    if banner:
        cv2.putText(frame, banner, (int(20 * s), h - int(30 * s)),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.1 * s, color, max(2, int(3 * s)))


def run_preview(source, template_path, goal=10, min_rep_s=1.5, out=None, show=True,
                beep=True, log=None):
    """Open the camera (source "0") or a video file and count live in an OpenCV window."""
    import cv2
    from .motion_io import load_cycle_template
    tpl = load_cycle_template(template_path)
    cap = open_capture(cv2, source)
    if not cap.isOpened():
        raise IOError(f"Cannot open {source}")
    cam = is_camera(source)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    session = LiveSession(tpl, goal, min_rep_s)
    banner, color, banner_until = "", (255, 255, 255), 0.0
    writer, i, t0 = None, 0, time.time()

    def handle(events, t):
        nonlocal banner, color, banner_until
        for ev in events:
            if beep:
                _sound("rep")
            banner, color = (("Too fast - slow down", (60, 160, 255)) if ev.too_fast
                             else ("Good!", (120, 255, 120)))
            banner_until = t + 1.5
            if ev.goal_reached:
                banner, color, banner_until = "Goal reached - please rest", (120, 255, 255), 1e9
                if beep:
                    _sound("goal")

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = (time.time() - t0) if cam else i / fps
        handle(session.process_frame(frame, t), t)
        if t > banner_until:
            banner = ""
        draw_joints(cv2, frame, session.last_points)
        draw_hud(cv2, frame, session.count, session.goal, banner, color)
        if out:
            if writer is None:
                h, w = frame.shape[:2]
                writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
            writer.write(frame)
        if show:
            cv2.imshow("Live repetition counter (q = quit)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        i += 1
    if not cam:
        handle(session.finish(), 0.0)
    cap.release()
    session.close()
    if writer:
        writer.release()
    if show:
        cv2.destroyAllWindows()
    print(f"Counted {session.count} / {session.goal} repetitions")
    if log:
        with open(log, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["rep", "completion_time_s", "duration_s"])
            for n, d in enumerate(session.reps, 1):
                w.writerow([n, f"{d.end_t:.2f}", f"{d.duration:.2f}"])
        print(f"Session log saved to {log}")
    return session.reps


def main():
    p = argparse.ArgumentParser(description="Live repetition counter preview")
    p.add_argument("--template", help="a routine's .template, a demo video or a saved cycle template")
    p.add_argument("--routine", help="id of a registered routine (instead of --template)")
    p.add_argument("--source", default="0", help='camera index (default "0") or a video file')
    p.add_argument("--goal", type=int, help="repetitions to do (default 10)")
    p.add_argument("--min-rep-s", type=float, default=1.5,
                   help="repetitions faster than this get a 'slow down' message")
    p.add_argument("--out", help="save the annotated video (mp4)")
    p.add_argument("--log", default="session_log.csv")
    p.add_argument("--no-display", action="store_true")
    p.add_argument("--no-sound", action="store_true")
    a = p.parse_args()
    goal = a.goal
    if a.routine:
        from pathlib import Path
        template_path = Path(__file__).resolve().parents[2] / "dataset" / f"routine-{a.routine}.template"
    elif a.template:
        template_path = a.template
    else:
        p.error("give --template or --routine")
    run_preview(a.source, template_path, goal or 10, a.min_rep_s, a.out,
                  not a.no_display, not a.no_sound, a.log)


if __name__ == "__main__":
    main()  