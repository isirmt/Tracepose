import queue
import threading
import time
import cv2
import numpy as np
import mediapipe as mp
from src.core.mediapipe_skeleton_extractor import BODY_JOINTS, extract_from_result

try:
    import winsound
except ImportError:
    winsound = None

NPZ_PATH = "dataset/extracted/skeleton_dataset.npz"
MODEL_PATH = "models/pose_landmarker_full.task"

# Tuning settings
PASS_THRESHOLD = 75.0   # Minimum % to pass a stage
MAX_ERROR = 0.80        # Average joint gap that drops the score to 0%
JOINT_WARN_GAP = 0.25   # Single joint gap that turns that dot red
PACE_TOLERANCE = 0.25   # Within +/- 25% of target pace counts as "GOOD PACE"

LINES = [
    (0, 1), (0, 6), (1, 7), (6, 7),  # torso
    (0, 2), (2, 4),                  # left arm
    (1, 3), (3, 5),                  # right arm
    (6, 8), (8, 10),                 # left leg
    (7, 9), (9, 11),                 # right leg
]


class AudioCues:
    """Plays tones in a background thread so the camera feed never freezes."""

    def __init__(self, enabled=True):
        self.enabled = enabled
        self._queue = queue.Queue()
        if enabled:
            threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            notes = self._queue.get()
            for freq, ms in notes:
                if winsound is not None:
                    winsound.Beep(freq, ms)
                else:
                    print("\a", end="", flush=True)
                    time.sleep(ms / 1000.0)

    def play(self, *notes):
        if self.enabled:
            self._queue.put(notes)


def get_available_poses(npz_path=NPZ_PATH):
    with np.load(npz_path, allow_pickle=True) as data:
        return sorted({str(label) for label in data["y"]})


def load_stage_poses(npz_path=NPZ_PATH, target_pose="squat"):
    """Loads start, mid1, optional mid2, and stop pose banks."""
    with np.load(npz_path, allow_pickle=True) as data:
        X = data["X"]
        y = data["y"]
        stage_frames = data["stage_frames"] if "stage_frames" in data else None

    matching = [i for i in range(len(X)) if str(y[i]).lower() == target_pose.lower()]
    if not matching:
        available = sorted({str(label) for label in y})
        raise ValueError(f"Pose '{target_pose}' not found. Available poses: {available}")

    def grab_window(clip, idx):
        return clip[max(0, idx - 1):min(len(clip), idx + 2)]

    start_list, mid1_list, mid2_list, stop_list = [], [], [], []

    for i in matching:
        c = np.asarray(X[i], dtype=np.float32)

        if stage_frames is None:
            start_i, mid1_i, mid2_i, stop_i = -1, -1, -1, -1
        elif stage_frames.shape[1] == 3:
            start_i, mid1_i, stop_i = [int(v) for v in stage_frames[i]]
            mid2_i = -1
        else:
            start_i, mid1_i, mid2_i, stop_i = [int(v) for v in stage_frames[i]]

        start_list.append(grab_window(c, start_i) if 0 <= start_i < len(c) else c[:3])

        if 0 <= mid1_i < len(c):
            mid1_list.append(grab_window(c, mid1_i))
        else:
            ref_start = c[start_i] if 0 <= start_i < len(c) else c[0]
            peak = int(np.argmax(np.linalg.norm(c - ref_start, axis=2).mean(axis=1)))
            mid1_list.append(grab_window(c, peak))

        if 0 <= mid2_i < len(c):
            mid2_list.append(grab_window(c, mid2_i))

        stop_list.append(grab_window(c, stop_i) if 0 <= stop_i < len(c) else c[-3:])

    return {
        "start": np.concatenate(start_list, axis=0),
        "mid1": np.concatenate(mid1_list, axis=0),
        "mid2": np.concatenate(mid2_list, axis=0) if mid2_list else None,
        "stop": np.concatenate(stop_list, axis=0),
    }


def score_pose(live_pose, ref_poses, max_error=MAX_ERROR):
    joint_gaps = np.linalg.norm(ref_poses - live_pose, axis=2)
    avg_gaps = joint_gaps.mean(axis=1)

    best_idx = int(np.argmin(avg_gaps))
    best_gap = float(avg_gaps[best_idx])
    best_joint_gaps = joint_gaps[best_idx]

    score_pct = max(0.0, (1.0 - best_gap / max_error) * 100.0)
    return score_pct, best_joint_gaps


def draw_live_feedback(frame, landmarks_2d, joint_gaps, score_pct, top_line, sub_line, pass_threshold):
    h, w = frame.shape[:2]
    is_good = score_pct >= pass_threshold
    line_color = (0, 220, 0) if is_good else (0, 140, 255)

    pts = [
        (int(landmarks_2d[idx].x * w), int(landmarks_2d[idx].y * h))
        for idx in BODY_JOINTS
    ]

    for a, b in LINES:
        cv2.line(frame, pts[a], pts[b], line_color, 3)

    for pt, gap in zip(pts, joint_gaps):
        dot_color = (0, 255, 0) if gap < JOINT_WARN_GAP else (0, 0, 255)
        cv2.circle(frame, pt, 6, dot_color, -1)

    banner_color = (0, 220, 0) if is_good else (0, 210, 255)
    cv2.rectangle(frame, (0, 0), (w, 72), (20, 20, 20), -1)
    cv2.putText(frame, top_line, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, banner_color, 2)
    cv2.putText(frame, sub_line, (12, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (220, 220, 220), 1)


def draw_status_banner(frame, title, subtitle, color=(0, 220, 0)):
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (w, 85), (20, 20, 20), -1)
    cv2.putText(frame, title, (15, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
    cv2.putText(frame, subtitle, (15, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 220), 1)


def run_live_pose_checker(
    target_pose="squats",
    target_sets=3,
    target_reps=10,
    pace_sec=3.0,        # Target seconds per rep (set to 0 to disable pacing beeps)
    rest_sec=20.0,       # Rest seconds between sets
    audio_enabled=True,
    npz_path=NPZ_PATH,
    model_path=MODEL_PATH,
    pass_threshold=PASS_THRESHOLD,
    camera_index=0,
):
    stages = load_stage_poses(npz_path, target_pose)
    has_mid2 = stages["mid2"] is not None
    audio = AudioCues(enabled=audio_enabled)

    print(
        f"Workout: {target_pose} | Goal: {target_sets} sets x {target_reps} reps | "
        f"Pace: {pace_sec}s/rep | Rest: {rest_sec}s"
    )

    is_stream = isinstance(camera_index, str) and camera_index.startswith(("http://", "https://", "rtsp://"))
    is_video_file = isinstance(camera_index, str) and not is_stream
    wait_ms = 33 if is_video_file else 1

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        print(f"Could not open video or camera: {camera_index}")
        return
    if is_stream:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_idx = 0
    last_ts = 0

    # Workout state
    mode = "active"      # "active" | "rest" | "done"
    current_set = 1
    reps = 0
    current_stage = "start"
    cooldown_until = 0.0

    # Pacing state
    set_started = False
    rep_start = 0.0
    pace_status = "Ready"
    next_beat = 0.0
    beat_step = 0        # 0 = move to Mid, 1 = return to Stop

    # Rest state
    rest_end = 0.0
    last_countdown = None

    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=1,
    )

    with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break

            if isinstance(camera_index, int):
                frame = cv2.flip(frame, 1)

            now = time.perf_counter()

            if mode == "done":
                draw_status_banner(
                    frame,
                    f"GOAL ACHIEVED! {target_sets}/{target_sets} Sets Complete",
                    f"{target_pose} ({target_sets}x{target_reps}) finished | Press Q to quit",
                    color=(0, 255, 0),
                )

            elif mode == "rest":
                remaining = max(0.0, rest_end - now)
                sec_left = int(np.ceil(remaining))

                # Play 3-2-1 countdown beeps before the next set starts
                if 1 <= sec_left <= 3 and sec_left != last_countdown:
                    audio.play((600, 100))
                    last_countdown = sec_left

                if remaining <= 0.0:
                    current_set += 1
                    reps = 0
                    current_stage = "start"
                    set_started = False
                    pace_status = "Ready"
                    mode = "active"
                    audio.play((950, 220))
                    print(f"--- Starting Set {current_set}/{target_sets} ---")
                else:
                    draw_status_banner(
                        frame,
                        f"SET {current_set}/{target_sets} COMPLETE! Rest: {sec_left}s",
                        f"Next up: Set {current_set + 1}/{target_sets} ({target_reps} reps) | Q: Quit",
                        color=(0, 210, 255),
                    )

            else:
                # Active set: play steady half-rep pacing cues once the set begins
                if set_started and pace_sec > 0 and now >= next_beat:
                    tone = (480, 90) if beat_step == 0 else (620, 90)
                    audio.play(tone)
                    beat_step = 1 - beat_step
                    next_beat = now + (pace_sec / 2.0)

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

                if is_video_file:
                    ts_ms = max(last_ts + 1, int((frame_idx / fps) * 1000))
                else:
                    ts_ms = max(last_ts + 1, int(now * 1000))
                last_ts = ts_ms
                frame_idx += 1

                result = landmarker.detect_for_video(mp_image, ts_ms)
                live_pose = extract_from_result(result)

                if live_pose is not None and result.pose_landmarks:
                    if current_stage == "mid_any":
                        s1, g1 = score_pose(live_pose, stages["mid1"])
                        s2, g2 = score_pose(live_pose, stages["mid2"])
                        if s1 >= s2:
                            score_pct, joint_gaps, hit_side = s1, g1, "mid1"
                        else:
                            score_pct, joint_gaps, hit_side = s2, g2, "mid2"

                        if score_pct >= pass_threshold:
                            current_stage = "mid2" if hit_side == "mid1" else "mid1"
                    else:
                        score_pct, joint_gaps = score_pose(live_pose, stages[current_stage])

                        if score_pct >= pass_threshold and now >= cooldown_until:
                            if current_stage == "start":
                                rep_start = now
                                if not set_started:
                                    set_started = True
                                    if pace_sec > 0:
                                        audio.play((480, 90))
                                        beat_step = 1
                                        next_beat = now + (pace_sec / 2.0)
                                current_stage = "mid_any" if has_mid2 else "mid1"

                            elif current_stage in ("mid1", "mid2"):
                                current_stage = "stop"

                            elif current_stage == "stop":
                                reps += 1
                                rep_time = now - rep_start

                                if pace_sec > 0:
                                    if rep_time < pace_sec * (1.0 - PACE_TOLERANCE):
                                        pace_status = f"SLOW DOWN ({rep_time:.1f}s)"
                                    elif rep_time > pace_sec * (1.0 + PACE_TOLERANCE):
                                        pace_status = f"SPEED UP ({rep_time:.1f}s)"
                                    else:
                                        pace_status = f"GOOD PACE ({rep_time:.1f}s)"

                                print(f"Set {current_set}/{target_sets} | Rep {reps}/{target_reps} | {pace_status}")

                                if reps >= target_reps:
                                    if current_set >= target_sets:
                                        mode = "done"
                                        audio.play((660, 120), (880, 120), (1100, 280))
                                        print("--> GOAL ACHIEVED! Workout complete!")
                                    else:
                                        mode = "rest"
                                        rest_end = now + rest_sec
                                        last_countdown = None
                                        audio.play((700, 120), (950, 220))
                                        print(f"--> Set {current_set} complete! Resting {rest_sec:.0f}s...")
                                else:
                                    audio.play((820, 120))
                                    current_stage = "start"
                                    cooldown_until = now + 0.4

                    next_text = "MID 1 OR 2" if current_stage == "mid_any" else current_stage.upper()
                    top_line = f"{target_pose} | Set {current_set}/{target_sets} | Rep {reps}/{target_reps} | Next: {next_text}"
                    sub_line = f"Match: {score_pct:.0f}% | Pace: {pace_status} (Target: {pace_sec:.1f}s) | Q: Quit"
                    draw_live_feedback(
                        frame, result.pose_landmarks[0], joint_gaps,
                        score_pct, top_line, sub_line, pass_threshold,
                    )
                else:
                    cv2.putText(frame, "Step back so your full body is visible", (15, 40),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)

            cv2.imshow("Live Pose Checker", frame)
            if cv2.waitKey(wait_ms) & 0xFF in (ord("q"), 27):
                break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    run_live_pose_checker(
        target_pose="squats",
        target_sets=3,
        target_reps=10,
        pace_sec=3.0,
        rest_sec=20.0,
    )