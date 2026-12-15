import cv2
import numpy as np

NPZ_PATH = "dataset/extracted/skeleton_dataset.npz"

# Connections using the 12 saved joints (0-5: shoulders/elbows/wrists, 6-11: hips/knees/ankles)
LINES = [
    (0, 1), (0, 6), (1, 7), (6, 7),  # torso
    (0, 2), (2, 4),                  # left arm
    (1, 3), (3, 5),                  # right arm
    (6, 8), (8, 10),                 # left leg
    (7, 9), (9, 11),                 # right leg
]

data = np.load(NPZ_PATH)
X, y, filenames = data["X"], data["y"], data["filenames"]

def draw_view(pose, axis_x, axis_y, title):
    canvas = np.zeros((500, 500, 3), dtype=np.uint8)
    cx, cy, scale = 250, 420, 85

    # Crosshair showing the hip center (0, 0)
    cv2.line(canvas, (cx, 0), (cx, 500), (40, 40, 40), 1)
    cv2.line(canvas, (0, cy), (500, cy), (40, 40, 40), 1)

    pts = [
        (int(cx + joint[axis_x] * scale), int(cy + joint[axis_y] * scale))
        for joint in pose
    ]

    for a, b in LINES:
        cv2.line(canvas, pts[a], pts[b], (0, 255, 0), 2)
    for pt in pts:
        cv2.circle(canvas, pt, 4, (0, 0, 255), -1)

    cv2.putText(canvas, title, (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    return canvas

def rotate_y(pose, degrees):
    rad = np.radians(degrees)
    c, s = np.cos(rad), np.sin(rad)
    rot = pose.copy()
    rot[:, 0] = pose[:, 0] * c + pose[:, 2] * s
    rot[:, 2] = -pose[:, 0] * s + pose[:, 2] * c
    return rot

clip_idx = 0
frame_idx = 0
playing = True

while True:
    clip = X[clip_idx]  # shape: (30, 12, 3)
    pose = clip[frame_idx]

    front = draw_view(pose, axis_x=0, axis_y=1, title="Front View")
    oblique = draw_view(rotate_y(pose, 45), axis_x=0, axis_y=1, title="Oblique View (45 deg)")
    side = draw_view(pose, axis_x=2, axis_y=1, title="Side View")
    combined = np.hstack([front, oblique, side])

    info = f"Clip {clip_idx + 1}/{len(X)} | {y[clip_idx]} ({filenames[clip_idx]}) | Frame {frame_idx + 1}/{len(clip)}"
    cv2.putText(combined, info, (15, 465), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    cv2.putText(combined, "SPACE: Play/Pause | N/P: Next/Prev Frame | C: Next Clip | Q: Quit",
                (15, 490), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

    cv2.imshow("Normalized 3D Skeleton Viewer", combined)
    key = cv2.waitKey(100 if playing else 0) & 0xFF

    if key == ord("q") or key == 27:
        break
    elif key == ord(" "):
        playing = not playing
    elif key == ord("n"):
        playing = False
        frame_idx = (frame_idx + 1) % len(clip)
    elif key == ord("p"):
        playing = False
        frame_idx = (frame_idx - 1) % len(clip)
    elif key == ord("c"):
        clip_idx = (clip_idx + 1) % len(X)
        frame_idx = 0
    elif playing:
        frame_idx = (frame_idx + 1) % len(clip)

cv2.destroyAllWindows()