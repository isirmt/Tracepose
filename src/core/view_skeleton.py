from pathlib import Path
import cv2
import numpy as np

NPZ_PATH = "dataset/extracted/skeleton_dataset.npz"
RAW_DIR = "dataset/raw_videos"

PANEL_W, PANEL_H = 360, 460
CX, CY, SCALE = PANEL_W // 2, 365, 75

LINES = [
    (0, 1), (0, 6), (1, 7), (6, 7),  # torso
    (0, 2), (2, 4),                  # left arm
    (1, 3), (3, 5),                  # right arm
    (6, 8), (8, 10),                 # left leg
    (7, 9), (9, 11),                 # right leg
]


def fit_frame(frame, target_w, target_h):
    h, w = frame.shape[:2]
    scale = min(target_w / w, target_h / h)
    new_w, new_h = int(w * scale), int(h * scale)
    resized = cv2.resize(frame, (new_w, new_h))

    canvas = np.zeros((target_h, target_w, 3), dtype=np.uint8)
    pad_x = (target_w - new_w) // 2
    pad_y = (target_h - new_h) // 2
    canvas[pad_y:pad_y + new_h, pad_x:pad_x + new_w] = resized
    return canvas, pad_x, pad_y, new_w, new_h


def load_extracted_frames(video_path, frame_indices):
    needed = set(int(i) for i in frame_indices)
    if not needed or not video_path.exists():
        return [None] * len(frame_indices)

    max_idx = max(needed)
    saved = {}
    cap = cv2.VideoCapture(str(video_path))
    idx = 0

    while cap.isOpened() and idx <= max_idx:
        ok, frame = cap.read()
        if not ok:
            break
        if idx in needed:
            saved[idx] = fit_frame(frame, PANEL_W, PANEL_H)
        idx += 1

    cap.release()
    return [saved.get(int(i), None) for i in frame_indices]


def draw_video_panel(frame_bundle, lm2d, frame_num):
    if frame_bundle is None or lm2d is None:
        canvas = np.zeros((PANEL_H, PANEL_W, 3), dtype=np.uint8)
        cv2.putText(canvas, "No video overlay", (70, PANEL_H // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        return canvas

    base_img, pad_x, pad_y, new_w, new_h = frame_bundle
    canvas = base_img.copy()

    pts = [
        (pad_x + int(lm2d[i, 0] * new_w), pad_y + int(lm2d[i, 1] * new_h))
        for i in range(len(lm2d))
    ]
    for a, b in LINES:
        cv2.line(canvas, pts[a], pts[b], (0, 255, 0), 2)
    for pt in pts:
        cv2.circle(canvas, pt, 4, (0, 0, 255), -1)

    cv2.putText(canvas, f"Video Frame #{frame_num}", (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    return canvas


def draw_view(pose, axis_x, axis_y, title):
    canvas = np.zeros((PANEL_H, PANEL_W, 3), dtype=np.uint8)

    cv2.line(canvas, (CX, 0), (CX, PANEL_H), (40, 40, 40), 1)
    cv2.line(canvas, (0, CY), (PANEL_W, CY), (40, 40, 40), 1)

    pts = [
        (int(CX + joint[axis_x] * SCALE), int(CY + joint[axis_y] * SCALE))
        for joint in pose
    ]

    for a, b in LINES:
        cv2.line(canvas, pts[a], pts[b], (0, 255, 0), 2)
    for pt in pts:
        cv2.circle(canvas, pt, 4, (0, 0, 255), -1)

    cv2.putText(canvas, title, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    return canvas


def rotate_oblique(pose, yaw_deg=45, pitch_deg=20):
    ry = np.radians(yaw_deg)
    cy, sy = np.cos(ry), np.sin(ry)
    rot = pose.copy()
    rot[:, 0] = pose[:, 0] * cy + pose[:, 2] * sy
    rot[:, 2] = -pose[:, 0] * sy + pose[:, 2] * cy

    rx = np.radians(pitch_deg)
    cx, sx = np.cos(rx), np.sin(rx)
    y_old, z_old = rot[:, 1].copy(), rot[:, 2].copy()
    rot[:, 1] = y_old * cx - z_old * sx
    rot[:, 2] = y_old * sx + z_old * cx
    return rot


def view_skeleton(npz_path=NPZ_PATH, raw_dir=RAW_DIR):
    with np.load(npz_path, allow_pickle=True) as data:
        arrays = {k: data[k] for k in data.files}

    X = arrays["X"]
    y = arrays["y"]
    filenames = arrays["filenames"]
    frame_indices = arrays.get("frame_indices")
    landmarks_2d = arrays.get("landmarks_2d")

    # [start, mid1, mid2, stop] per clip (-1 = Auto / Unused)
    if "stage_frames" in arrays and len(arrays["stage_frames"]) == len(X):
        old = arrays["stage_frames"].astype(np.int32)
        if old.shape[1] == 3:
            empty_mid2 = np.full(len(X), -1, dtype=np.int32)
            stage_frames = np.column_stack([old[:, 0], old[:, 1], empty_mid2, old[:, 2]])
        else:
            stage_frames = old.copy()
    else:
        stage_frames = np.full((len(X), 4), -1, dtype=np.int32)

    raw_root = Path(raw_dir)
    clip_idx = 0
    frame_idx = 0
    playing = True
    dirty = False
    status = ""

    def load_clip_video(c):
        if frame_indices is None:
            return [None] * len(X[c])
        vid_path = raw_root / str(y[c]) / str(filenames[c])
        return load_extracted_frames(vid_path, frame_indices[c])

    video_frames = load_clip_video(clip_idx)

    while True:
        clip = X[clip_idx]
        pose = clip[frame_idx]

        lm2d = landmarks_2d[clip_idx][frame_idx] if landmarks_2d is not None else None
        vid_num = int(frame_indices[clip_idx][frame_idx]) if frame_indices is not None else -1

        video = draw_video_panel(video_frames[frame_idx], lm2d, vid_num)
        front = draw_view(pose, axis_x=0, axis_y=1, title="Front View")
        oblique = draw_view(rotate_oblique(pose, yaw_deg=60, pitch_deg=-20), axis_x=0, axis_y=1, title="Oblique View")
        side = draw_view(pose, axis_x=2, axis_y=1, title="Side View")
        combined = np.hstack([video, front, oblique, side])

        marks = stage_frames[clip_idx]
        mark_str = (
            f"1:Start={marks[0] + 1 if marks[0] >= 0 else 'Auto'} | "
            f"2:Mid1={marks[1] + 1 if marks[1] >= 0 else 'Auto'} | "
            f"3:Mid2={marks[2] + 1 if marks[2] >= 0 else 'None'} | "
            f"4:Stop={marks[3] + 1 if marks[3] >= 0 else 'Auto'}"
        )
        on_tags = [name for name, idx in zip(["START", "MID1", "MID2", "STOP"], marks) if idx == frame_idx]
        on_str = f" [{'/'.join(on_tags)}]" if on_tags else ""
        unsaved_str = " [UNSAVED]" if dirty else ""
        status_str = f" | {status}" if status else ""

        cv2.rectangle(combined, (0, PANEL_H - 68), (PANEL_W * 4, PANEL_H), (20, 20, 20), -1)
        info = f"Clip {clip_idx + 1}/{len(X)} | {y[clip_idx]} ({filenames[clip_idx]}) | Frame {frame_idx + 1}/{len(clip)}{on_str}{unsaved_str}{status_str}"
        cv2.putText(combined, info, (12, PANEL_H - 46), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (0, 255, 255), 1)
        cv2.putText(combined, f"Marks: {mark_str}", (12, PANEL_H - 26), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (120, 255, 120), 1)
        cv2.putText(
            combined,
            "SPACE: Play/Pause | N/P: Frame | C/B: Clip | 1/2/3/4: Start/Mid1/Mid2/Stop | 0: Reset | S: Save | Q: Quit",
            (12, PANEL_H - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1,
        )

        cv2.imshow("Normalized 3D Skeleton Viewer", combined)
        key = cv2.waitKey(33 if playing else 0) & 0xFF

        if key == ord("q") or key == 27:
            break
        elif key == ord(" "):
            playing = not playing
            status = ""
        elif key == ord("n"):
            playing = False
            frame_idx = (frame_idx + 1) % len(clip)
            status = ""
        elif key == ord("p"):
            playing = False
            frame_idx = (frame_idx - 1) % len(clip)
            status = ""
        elif key == ord("c"):
            clip_idx = (clip_idx + 1) % len(X)
            frame_idx = 0
            status = ""
            video_frames = load_clip_video(clip_idx)
        elif key == ord("b"):
            clip_idx = (clip_idx - 1) % len(X)
            frame_idx = 0
            status = ""
            video_frames = load_clip_video(clip_idx)
        elif key == ord("1"):
            stage_frames[clip_idx, 0] = frame_idx
            dirty = True
            status = f"Marked START = Frame {frame_idx + 1}"
        elif key == ord("2"):
            stage_frames[clip_idx, 1] = frame_idx
            dirty = True
            status = f"Marked MID 1 = Frame {frame_idx + 1}"
        elif key == ord("3"):
            stage_frames[clip_idx, 2] = frame_idx
            dirty = True
            status = f"Marked MID 2 = Frame {frame_idx + 1}"
        elif key == ord("4"):
            stage_frames[clip_idx, 3] = frame_idx
            dirty = True
            status = f"Marked STOP = Frame {frame_idx + 1}"
        elif key == ord("0"):
            stage_frames[clip_idx] = -1
            dirty = True
            status = "Marks reset to Auto"
        elif key == ord("s"):
            arrays["stage_frames"] = stage_frames
            np.savez_compressed(npz_path, **arrays)
            dirty = False
            status = "Saved to .npz!"
        elif playing:
            frame_idx = (frame_idx + 1) % len(clip)

    cv2.destroyAllWindows()


if __name__ == "__main__":
    view_skeleton()