"""Step 1 - video -> body landmarks, using the MediaPipe Pose Landmarker.

Landmarks are cached in a .npz file so the (slow) pose estimation only has to
run once per video.  Stored arrays:
    lm2d  (T, 33, 2)  pixel coordinates (x * width, y * height)
    lm3d  (T, 33, 3)  MediaPipe "world" landmarks, metres, hip-centred
    vis   (T, 33)     landmark visibility / confidence
    t     (T,)        frame time in seconds
    fps   ()          frame rate of the video
Frames where no person was found contain NaN (and visibility 0).
"""
import os
import urllib.request

import numpy as np

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
             "pose_landmarker_full/float16/latest/pose_landmarker_full.task")
# the model file (~9 MB) is stored in <repo>/data/models/, which is git-ignored
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                          "data", "models", "pose_landmarker_full.task")


def ensure_model(path=MODEL_PATH):
    """Download the pose model file the first time it is needed."""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"Downloading pose model to {path} ...")
        urllib.request.urlretrieve(MODEL_URL, path)
    return path


class PoseExtractor:
    """Thin wrapper around mediapipe's PoseLandmarker (VIDEO running mode)."""

    def __init__(self, model_path=None):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        self._mp = mp
        options = vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(
                model_asset_path=ensure_model(model_path or MODEL_PATH)),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1)
        self._landmarker = vision.PoseLandmarker.create_from_options(options)
        self._last_ts = -1

    def process(self, frame_bgr, ts_ms):
        """Return (lm2d, lm3d, vis) for one BGR frame, or None if no person."""
        import cv2
        h, w = frame_bgr.shape[:2]
        ts_ms = max(int(ts_ms), self._last_ts + 1)  # must strictly increase
        self._last_ts = ts_ms
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, ts_ms)
        if not result.pose_landmarks:
            return None
        img_lm = result.pose_landmarks[0]
        world_lm = result.pose_world_landmarks[0]
        lm2d = np.array([[p.x * w, p.y * h] for p in img_lm])
        lm3d = np.array([[p.x, p.y, p.z] for p in world_lm])
        vis = np.array([p.visibility for p in img_lm])
        return lm2d, lm3d, vis

    def close(self):
        self._landmarker.close()


def extract_landmarks(video_path, out_path=None, progress=True, duration_s=None,
                      target_fps=15.0):
    """Run pose estimation on a whole video file and save an .npz cache.

    duration_s: real length of the recording in seconds.  Browser recordings
        (.webm) carry no reliable frame rate, so the rate is worked out as
        frames / duration.
    target_fps: frames are skipped so that about this many per second are
        analysed (the features are resampled to 15 fps anyway); None = all.
    """
    import cv2
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise IOError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    if duration_s:
        n = 0
        while cap.grab():
            n += 1
        cap.release()
        cap = cv2.VideoCapture(video_path)
        fps = n / duration_s if n else 30.0
    if not 1.0 <= fps <= 240.0:
        fps = 30.0
    step = max(1, int(round(fps / target_fps))) if target_fps else 1
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    pose = PoseExtractor()
    lm2d, lm3d, vis, times = [], [], [], []
    nan2, nan3, vis0 = np.full((33, 2), np.nan), np.full((33, 3), np.nan), np.zeros(33)
    i = 0
    while True:
        if i % step:
            if not cap.grab():
                break
            i += 1
            continue
        ok, frame = cap.read()
        if not ok:
            break
        res = pose.process(frame, i * 1000.0 / fps)
        a, b, c = res if res is not None else (nan2, nan3, vis0)
        lm2d.append(a)
        lm3d.append(b)
        vis.append(c)
        times.append(i / fps)
        i += 1
        if progress and i % 100 == 0:
            print(f"  frame {i}/{total}")
    pose.close()
    cap.release()
    if len(times) < 10:
        raise ValueError("The video is too short or could not be read.")
    data = dict(lm2d=np.array(lm2d), lm3d=np.array(lm3d), vis=np.array(vis),
                t=np.array(times), fps=np.float64(fps))
    out_path = out_path or default_cache_path(video_path)
    np.savez_compressed(out_path, **data)
    if progress:
        print(f"Saved landmarks for {len(times)} frames to {out_path}")
    return data


def default_cache_path(video_path):
    return os.path.splitext(video_path)[0] + "_pose.npz"


def load_landmarks(path):
    """Load landmarks from an .npz file, or from a video (using/creating a cache)."""
    if path.lower().endswith(".npz"):
        d = np.load(path)
        return {k: d[k] for k in d.files}
    cache = default_cache_path(path)
    if os.path.exists(cache):
        return load_landmarks(cache)
    return extract_landmarks(path, cache)
