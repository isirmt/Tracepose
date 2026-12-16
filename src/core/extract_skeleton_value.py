from pathlib import Path
import numpy as np
from src.core.mediapipe_skeleton_extractor import extract_from_video


# NEW: lets NumPy save clips that have different lengths
def pack_clips(items, fixed_length):
    if fixed_length:
        return np.array(items)
    arr = np.empty(len(items), dtype=object)
    for i, item in enumerate(items):
        arr[i] = item
    return arr


def build_skeleton_dataset(
    raw_dir="dataset/raw_videos",
    output_file="dataset/extracted/skeleton_dataset.npz",
    model_path="models/pose_landmarker_full.task",
    video_exts=(".mp4", ".mov"),
    num_frames=None,  # CHANGED: was 30
):
    RAW_DIR = Path(raw_dir)
    OUTPUT_FILE = Path(output_file)
    MODEL_PATH = str(model_path)
    VIDEO_EXTS = {ext.lower() for ext in video_exts}

    X_list = []
    y_list = []
    filenames = []
    frame_indices_list = []
    landmarks_2d_list = []

    for label_dir in sorted(RAW_DIR.iterdir()):
        if not label_dir.is_dir():
            continue

        for video_path in sorted(label_dir.iterdir()):
            if video_path.suffix.lower() not in VIDEO_EXTS:
                continue

            print(f"Processing {label_dir.name}/{video_path.name}...")

            clip, frame_idx_arr, lm_2d_arr = extract_from_video(
                video_path,
                model_path=MODEL_PATH,
                num_frames=num_frames,
                return_metadata=True,
            )

            if clip is not None:
                X_list.append(clip)
                y_list.append(label_dir.name)
                filenames.append(video_path.name)
                frame_indices_list.append(frame_idx_arr)
                landmarks_2d_list.append(lm_2d_arr)
            else:
                print(f"  Skipped {video_path.name} (no pose found)")

    if not X_list:
        print("No valid videos were processed.")
        return None, None, None

    # CHANGED: pack variable-length clips safely
    fixed = num_frames is not None
    X = pack_clips(X_list, fixed)
    y = np.array(y_list)
    filenames = np.array(filenames)
    frame_indices = pack_clips(frame_indices_list, fixed)
    landmarks_2d = pack_clips(landmarks_2d_list, fixed)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        OUTPUT_FILE,
        X=X,
        y=y,
        filenames=filenames,
        frame_indices=frame_indices,
        landmarks_2d=landmarks_2d,
    )

    print(f"Saved {len(X)} clips to {OUTPUT_FILE} (frames per clip: {[len(c) for c in X]})")
    return X, y, filenames


if __name__ == "__main__":
    build_skeleton_dataset()