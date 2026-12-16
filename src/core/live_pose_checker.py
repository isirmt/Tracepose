import time
import cv2
import numpy as np
import mediapipe as mp
from src.core.mediapipe_skeleton_extractor import BODY_JOINTS, extract_from_result

NPZ_PATH = "dataset/extracted/skeleton_dataset.npz"
MODEL_PATH = "models/pose_landmarker_full.task"

# Tuning settings
PASS_THRESHOLD = 75.0   # Minimum % to pass a stage
MAX_ERROR = 0.80        # Average joint gap that drops the score to 0%
JOINT_WARN_GAP = 0.25   # Single joint gap that turns that dot red

LINES = [
    (0, 1), (0, 6), (1, 7), (6, 7),  # torso
    (0, 2), (2, 4),                  # left arm
    (1, 3), (3, 5),                  # right arm
    (6, 8), (8, 10),                 # left leg
    (7, 9), (9, 11),                 # right leg
]


def get_available_poses(npz_path=NPZ_PATH):
    """Returns a sorted list of all exercise names saved in the dataset."""
    with np.load(npz_path, allow_pickle=True) as data:
        return sorted({str(label) for label in data["y"]})


def load_reference_poses(npz_path=NPZ_PATH, target_pose="squat"):
    """Loads every saved 3D frame of target_pose into one combined bank."""
    with np.load(npz_path, allow_pickle=True) as data:
        X = data["X"]
        y = data["y"]

    clips = [X[i] for i in range(len(X)) if str(y[i]).lower() == target_pose.lower()]
    if not clips:
        available = sorted({str(label) for label in y})
        raise ValueError(f"Pose '{target_pose}' not found. Available poses: {available}")

    return np.concatenate(clips, axis=0).astype(np.float32)


def load_stage_poses(npz_path=NPZ_PATH, target_pose="squat"):
    """Loads start, mid1, optional mid2, and stop pose banks (falls back to auto if unmarked)."""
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

        # Start
        start_list.append(grab_window(c, start_i) if 0 <= start_i < len(c) else c[:3])

        # Mid 1
        if 0 <= mid1_i < len(c):
            mid1_list.append(grab_window(c, mid1_i))
        else:
            ref_start = c[start_i] if 0 <= start_i < len(c) else c[0]
            peak = int(np.argmax(np.linalg.norm(c - ref_start, axis=2).mean(axis=1)))
            mid1_list.append(grab_window(c, peak))

        # Mid 2 (only included when manually marked)
        if 0 <= mid2_i < len(c):
            mid2_list.append(grab_window(c, mid2_i))

        # Stop
        stop_list.append(grab_window(c, stop_i) if 0 <= stop_i < len(c) else c[-3:])

    return {
        "start": np.concatenate(start_list, axis=0),
        "mid1": np.concatenate(mid1_list, axis=0),
        "mid2": np.concatenate(mid2_list, axis=0) if mid2_list else None,
        "stop": np.concatenate(stop_list, axis=0),
    }


def score_pose(live_pose, ref_poses, max_error=MAX_ERROR):
    """Compares one live (12, 3) pose against reference frames and returns (score_%, per_joint_gaps)."""
    joint_gaps = np.linalg.norm(ref_poses - live_pose, axis=2)
    avg_gaps = joint_gaps.mean(axis=1)

    best_idx = int(np.argmin(avg_gaps))
    best_gap = float(avg_gaps[best_idx])
    best_joint_gaps = joint_gaps[best_idx]

    score_pct = max(0.0, (1.0 - best_gap / max_error) * 100.0)
    return score_pct, best_joint_gaps


def draw_live_feedback(frame, landmarks_2d, joint_gaps, score_pct, label_text, pass_threshold):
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

    status = "ACCURATE" if is_good else "ADJUST"
    banner_color = (0, 220, 0) if is_good else (0, 0, 255)

    cv2.rectangle(frame, (0, 0), (w, 72), (20, 20, 20), -1)
    cv2.putText(
        frame,
        f"{label_text} | {score_pct:.1f}% ({status})",
        (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, banner_color, 2,
    )
    cv2.putText(
        frame,
        f"Target: >= {pass_threshold:.0f}% | Green dot = Good, Red dot = Off | Q: Quit",
        (12, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (210, 210, 210), 1,
    )


def run_live_pose_checker(
    target_pose="squat",
    npz_path=NPZ_PATH,
    model_path=MODEL_PATH,
    pass_threshold=PASS_THRESHOLD,
    camera_index=0,
):
    stages = load_stage_poses(npz_path, target_pose)
    has_mid2 = stages["mid2"] is not None
    print(
        f"Loaded '{target_pose}' — "
        f"start: {len(stages['start'])}, "
        f"mid1: {len(stages['mid1'])}, "
        f"mid2: {len(stages['mid2']) if has_mid2 else 0}, "
        f"stop: {len(stages['stop'])}"
    )

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        print(f"Could not open video or camera: {camera_index}")
        return

    is_video_file = isinstance(camera_index, str)
    wait_ms = 33 if is_video_file else 1

    current_stage = "start"
    reps = 0

    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=1,
    )

    last_ts = 0

    with mp.tasks.vision.PoseLandmarker.create_from_options(options) as landmarker:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break

            if not is_video_file:
                frame = cv2.flip(frame, 1)

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            now_ms = int(time.perf_counter() * 1000)
            ts_ms = max(last_ts + 1, now_ms)
            last_ts = ts_ms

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
                        print(f"Passed {hit_side.upper()} ({score_pct:.1f}%)")
                        current_stage = "mid2" if hit_side == "mid1" else "mid1"
                else:
                    score_pct, joint_gaps = score_pose(live_pose, stages[current_stage])
                    if score_pct >= pass_threshold:
                        print(f"Passed {current_stage.upper()} ({score_pct:.1f}%)")
                        if current_stage == "start":
                            current_stage = "mid_any" if has_mid2 else "mid1"
                        elif current_stage in ("mid1", "mid2"):
                            current_stage = "stop"
                        elif current_stage == "stop":
                            reps += 1
                            print(f"--> Rep {reps} completed!")
                            current_stage = "start"

                next_text = "MID 1 OR 2" if current_stage == "mid_any" else current_stage.upper()
                label_text = f"{target_pose} | Next: {next_text} | Reps: {reps}"
                draw_live_feedback(
                    frame, result.pose_landmarks[0], joint_gaps,
                    score_pct, label_text, pass_threshold,
                )
            else:
                cv2.putText(frame, "Step back so your full body is visible", (15, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)

            cv2.imshow("Live Pose Checker", frame)
            if cv2.waitKey(wait_ms) & 0xFF in (ord("q"), 27):
                break

    cap.release()
    cv2.destroyAllWindows()
    print(f"Done. Total reps: {reps} | Stopped while waiting for: {current_stage.upper()}")


if __name__ == "__main__":
    run_live_pose_checker(target_pose="squats")