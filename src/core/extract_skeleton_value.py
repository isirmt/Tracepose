from pathlib import Path
import numpy as np
from src.core.mediapipe_skeleton_extractor import extract_from_video

RAW_DIR = Path("dataset/raw_videos")
OUTPUT_FILE = Path("dataset/extracted/skeleton_dataset.npz")
MODEL_PATH = "models/pose_landmarker_full.task"
VIDEO_EXTS = {".mp4", ".mov"}

OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

X, y, filenames = [], [], []

for label_dir in sorted(RAW_DIR.iterdir()):
    if not label_dir.is_dir():
        continue

    label = label_dir.name
    for video_path in sorted(label_dir.iterdir()):
        if video_path.suffix.lower() not in VIDEO_EXTS:
            continue

        print(f"Extracting [{label}] {video_path.name}...")
        clip = extract_from_video(video_path, model_path=MODEL_PATH, num_frames=30)

        if clip is not None:
            X.append(clip)
            y.append(label)
            filenames.append(video_path.name)
        else:
            print(f"  Skipped {video_path.name} (fewer than 5 valid frames)")

X_arr = np.array(X, dtype=np.float32)
np.savez_compressed(
    OUTPUT_FILE,
    X=X_arr,
    y=np.array(y),
    filenames=np.array(filenames),
)
print(f"\nSaved {len(X)} clips with shape {X_arr.shape} to {OUTPUT_FILE}")

