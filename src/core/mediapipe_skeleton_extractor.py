from pathlib import Path
import sys
import cv2
import numpy as np
import mediapipe as mp

# 12 main body joints (shoulders, elbows, wrists, hips, knees, ankles)
BODY_JOINTS = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_HIP, RIGHT_HIP = 23, 24
LEFT_ANKLE, RIGHT_ANKLE = 27, 28


def normalize_pose_3d(world_landmarks, *, use_floor=True):
    """Centers horizontally on hips, rotates to face forward, scales by torso, and pins lowest foot to floor."""
    pts = np.array([[lm.x, lm.y, lm.z] for lm in world_landmarks], dtype=np.float32)

    # 1. Center horizontally at the hip midpoint
    hip_center = (pts[LEFT_HIP] + pts[RIGHT_HIP]) / 2.0
    pts = pts - hip_center

    # 2. Rotate around the vertical axis so the hips always face straight ahead
    hip_vec = pts[RIGHT_HIP] - pts[LEFT_HIP]
    angle = np.arctan2(hip_vec[2], hip_vec[0])
    cos_a, sin_a = np.cos(angle), np.sin(angle)

    rotated_x = pts[:, 0] * cos_a + pts[:, 2] * sin_a
    rotated_z = -pts[:, 0] * sin_a + pts[:, 2] * cos_a
    pts[:, 0] = rotated_x
    pts[:, 2] = rotated_z

    # 3. Scale by torso length so tall and short people match
    shoulder_center = (pts[LEFT_SHOULDER] + pts[RIGHT_SHOULDER]) / 2.0
    torso_length = np.linalg.norm(shoulder_center)
    if torso_length < 1e-6:
        return None

    pts = pts / torso_length

    # 4. Pin the lowest ankle to the floor (y = 0) so hips can move up and down
    if use_floor:
        floor_y = max(pts[LEFT_ANKLE, 1], pts[RIGHT_ANKLE, 1])
        pts[:, 1] -= floor_y

    return pts[BODY_JOINTS]  # shape: (12, 3)


def level_clip_tilt(clip):
    """Fixes camera tilt using the straightest standing frame in the clip."""
    # In our 12 saved joints: 0,1 = shoulders, 10,11 = ankles
    shoulder_mids = (clip[:, 0] + clip[:, 1]) / 2.0
    ankle_mids = (clip[:, 10] + clip[:, 11]) / 2.0

    # Find the frame where the person is standing tallest (Y points downward)
    heights = ankle_mids[:, 1] - shoulder_mids[:, 1]
    tallest_idx = int(np.argmax(heights))

    up_vec = shoulder_mids[tallest_idx] - ankle_mids[tallest_idx]
    length = np.linalg.norm(up_vec)
    if length < 1e-6:
        return clip

    # Rotate the whole clip so that standing frame points straight up (0, -1, 0)
    v = up_vec / length
    target = np.array([0.0, -1.0, 0.0], dtype=np.float32)
    axis = np.cross(v, target)
    sin_a = np.linalg.norm(axis)
    cos_a = float(np.dot(v, target))

    if sin_a > 1e-6:
        K = np.array([
            [0.0, -axis[2], axis[1]],
            [axis[2], 0.0, -axis[0]],
            [-axis[1], axis[0], 0.0],
        ], dtype=np.float32)
        R = np.eye(3, dtype=np.float32) + K + (K @ K) * ((1.0 - cos_a) / (sin_a ** 2))
        clip = clip @ R.T

    # Re-pin the lowest ankle to the floor (y = 0) after tilting back
    floor_y = np.maximum(clip[:, 10, 1], clip[:, 11, 1])[:, None]
    clip[:, :, 1] -= floor_y
    return clip


def extract_from_result(result):
    """Helper for live webcam mode: returns (12, 3) normalized 3D pose or None."""
    if not result.pose_world_landmarks:
        return None
    return normalize_pose_3d(result.pose_world_landmarks[0])


MODEL = (Path(sys._MEIPASS) if getattr(sys, "frozen", False)
         else Path(__file__).resolve().parents[2]) / "models" / "pose_landmarker_full.task"


def video_detector(model_path=MODEL):
    # Loading bytes also works with non-ASCII Windows project paths.
    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=Path(model_path).read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_poses=1,
    )
    return mp.tasks.vision.PoseLandmarker.create_from_options(options)


MIN_CONFIDENCE = 0.5


def joint_confidence(point):
    values = (point.visibility, point.presence)
    if any(v is None or not np.isfinite(v) for v in values):
        return 0.0
    return min(values)


def image_joints(result):
    """Keep anatomical indices but suppress unreliable or off-screen endpoints."""
    if not result.pose_landmarks:
        return {}
    landmarks = result.pose_landmarks[0]
    return {i: (pt.x, pt.y) for i in BODY_JOINTS
            if joint_confidence(pt := landmarks[i]) >= MIN_CONFIDENCE
            and 0 <= pt.x < 1 and 0 <= pt.y < 1}


def detect_rgb(detector, rgb, timestamp):
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    return detector.detect_for_video(image, timestamp)


def extract_from_video(video_path, model_path=MODEL, num_frames=None, return_metadata=False):
    """Extract normalized 3D skeletons from a video file."""
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    valid_frames = []
    valid_frame_nums = []
    valid_2d = []
    frame_idx = 0
    last_ts = -1

    with video_detector(model_path) as landmarker:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            ts_ms = max(last_ts + 1, int((frame_idx / fps) * 1000))
            last_ts = ts_ms

            result = detect_rgb(landmarker, rgb, ts_ms)
            pose_3d = extract_from_result(result)
            if pose_3d is not None and result.pose_landmarks:
                lm2d = result.pose_landmarks[0]
                pts_2d = np.array([[lm2d[i].x, lm2d[i].y] for i in BODY_JOINTS], dtype=np.float32)
                valid_frames.append(pose_3d)
                valid_frame_nums.append(frame_idx)
                valid_2d.append(pts_2d)

            frame_idx += 1

    cap.release()

    if not valid_frames:
        return (None, None, None) if return_metadata else None

    if num_frames is None:
        clip = np.array(valid_frames, dtype=np.float32)
        frame_indices = np.array(valid_frame_nums, dtype=np.int32)
        landmarks_2d = np.array(valid_2d, dtype=np.float32)
    else:
        indices = np.linspace(0, len(valid_frames) - 1, num_frames).astype(int)
        clip = np.array(valid_frames, dtype=np.float32)[indices]
        frame_indices = np.array(valid_frame_nums, dtype=np.int32)[indices]
        landmarks_2d = np.array(valid_2d, dtype=np.float32)[indices]

    # clip = level_clip_tilt(clip)

    if return_metadata:
        return clip, frame_indices, landmarks_2d

    return clip
