from pathlib import Path
import numpy as np
from src.core.mediapipe_skeleton_extractor import extract_from_video


def build_skeleton_dataset(
    raw_dir="dataset/raw_videos",
    output_file="dataset/extracted/skeleton_dataset.npz",
    model_path="models/pose_landmarker_full.task",
    video_exts=(".mp4", ".mov"),
    num_frames=30,
):
    RAW_DIR = Path(raw_dir)
    OUTPUT_FILE = Path(output_file)
    MODEL_PATH = str(model_path)
    VIDEO_EXTS = {ext.lower() for ext in video_exts}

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
            clip = extract_from_video(video_path, model_path=MODEL_PATH, num_frames=num_frames)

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
    return X, y, filenames


if __name__ == "__main__":
    build_skeleton_dataset()

