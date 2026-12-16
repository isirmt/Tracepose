"""Step 2 - landmarks -> time-series features.

Two feature families are computed for every video:
  * joint angles (shoulder-elbow-wrist etc.), in units of 90 degrees
  * body-centred coordinates of the wrists/elbows/knees/ankles, in "torso
    lengths", expressed in a frame attached to the person's body
    (origin = mid-hip, up axis = hip->shoulder, lateral axis = shoulder line).

mode="2d" uses the image pixels; mode="3d" uses MediaPipe's 3D world landmarks.
The 3D body-centred version is the one that should be insensitive to the
camera viewpoint (the hypothesis of the project).

The app itself stores skeletons as `PoseSequence` (12 normalised joints, see
pose_sequence.py).  `landmarks_from_sequence()` / `embed_joints()` below turn those into the
33-landmark layout used here, so the app and these functions share ONE pose extraction.
The app only has 3D data, so templates built from it are always mode="3d".
"""
import numpy as np
from scipy.signal import savgol_filter

# MediaPipe Pose landmark indices
IDX = dict(L_shoulder=11, R_shoulder=12, L_elbow=13, R_elbow=14,
           L_wrist=15, R_wrist=16, L_hip=23, R_hip=24,
           L_knee=25, R_knee=26, L_ankle=27, R_ankle=28)

# angle name -> (point A, vertex B, point C): angle at B between BA and BC
ANGLES = {
    "L_elbow_angle": ("L_shoulder", "L_elbow", "L_wrist"),
    "R_elbow_angle": ("R_shoulder", "R_elbow", "R_wrist"),
    "L_shoulder_angle": ("L_hip", "L_shoulder", "L_elbow"),
    "R_shoulder_angle": ("R_hip", "R_shoulder", "R_elbow"),
    "L_hip_angle": ("L_shoulder", "L_hip", "L_knee"),
    "R_hip_angle": ("R_shoulder", "R_hip", "R_knee"),
    "L_knee_angle": ("L_hip", "L_knee", "L_ankle"),
    "R_knee_angle": ("R_hip", "R_knee", "R_ankle"),
}
POINTS = ["L_wrist", "R_wrist", "L_elbow", "R_elbow",
          "L_knee", "R_knee", "L_ankle", "R_ankle"]
ANGLE_SCALE = 90.0  # degrees -> feature units


def embed_joints(pose, confidence, valid, joint_ids):
    """(..., J, 3) normalised joints -> (lm3d (..., 33, 3), vis (..., 33)).

    Joints that were not tracked stay NaN with visibility 0, so build_features() treats
    them as missing (it never turns a missing coordinate into a number).
    """
    pose = np.asarray(pose, dtype=float)
    lead = pose.shape[:-2]
    lm3d = np.full(lead + (33, 3), np.nan)
    vis = np.zeros(lead + (33,))
    ids = list(joint_ids)
    lm3d[..., ids, :] = pose
    vis[..., ids] = np.where(valid, confidence, 0.0)
    return lm3d, vis


def landmarks_from_sequence(seq):
    """PoseSequence -> the landmark dict that build_features()/register()/counters expect."""
    lm3d, vis = embed_joints(seq.pose, seq.confidence, seq.valid, seq.metadata["joint_ids"])
    return dict(lm3d=lm3d, vis=vis, t=seq.timestamp_ms / 1000.0)


def _angle(a, b, c):
    """Angle (degrees) at b between vectors b->a and b->c; works on (T, d)."""
    ba, bc = a - b, c - b
    with np.errstate(invalid="ignore", divide="ignore"):
        cosv = np.sum(ba * bc, axis=-1) / (
            np.linalg.norm(ba, axis=-1) * np.linalg.norm(bc, axis=-1))
    return np.degrees(np.arccos(np.clip(cosv, -1.0, 1.0)))


def _body_coords(P):
    """Express landmarks in a body-centred frame.  Returns {point: [axis arrays]}."""
    d = P.shape[-1]
    mid_hip = (P[:, IDX["L_hip"]] + P[:, IDX["R_hip"]]) / 2
    mid_sh = (P[:, IDX["L_shoulder"]] + P[:, IDX["R_shoulder"]]) / 2
    up = mid_sh - mid_hip
    with np.errstate(invalid="ignore", divide="ignore"):
        torso = np.linalg.norm(up, axis=-1, keepdims=True)
        up = up / torso
        if d == 2:
            axes = [np.stack([-up[:, 1], up[:, 0]], axis=-1), up]
        else:
            lat = P[:, IDX["R_shoulder"]] - P[:, IDX["L_shoulder"]]
            lat = lat - np.sum(lat * up, axis=-1, keepdims=True) * up
            lat = lat / np.linalg.norm(lat, axis=-1, keepdims=True)
            axes = [lat, up, np.cross(lat, up)]
        out = {}
        for name in POINTS:
            v = (P[:, IDX[name]] - mid_hip) / torso
            out[name] = [np.sum(v * ax, axis=-1) for ax in axes]
    return out


def resample_features(t, feats, valid, fps_out=15.0, smooth_s=0.3):
    """Fill low-confidence gaps, resample to a common frame rate and smooth."""
    tg = np.arange(t[0], t[-1], 1.0 / fps_out)
    names, cols = [], []
    for name, x in feats.items():
        ok = valid[name] & np.isfinite(x)
        if ok.sum() < max(10, 0.5 * len(x)):
            continue  # feature not reliably visible in this video
        cols.append(np.interp(tg, t[ok], x[ok]))
        names.append(name)
    if not cols:
        raise ValueError("No body landmark was visible well enough to compute features.")
    X = np.stack(cols, axis=1)
    w = max(5, int(round(smooth_s * fps_out)) | 1)
    if len(X) > w:
        X = savgol_filter(X, w, 2, axis=0)
    return names, X, tg


def build_features(lm, mode="3d", fps_out=15.0, min_vis=0.5):
    """landmarks dict -> (feature names, X[T, F], time grid)."""
    if mode not in ("2d", "3d"):
        raise ValueError("mode must be '2d' or '3d'")
    if mode == "2d" and lm.get("lm2d") is None:
        raise ValueError("No 2D landmarks available here; use a 3D template")
    P = lm["lm3d"] if mode == "3d" else lm["lm2d"]
    vis = lm["vis"]
    t = np.asarray(lm["t"], dtype=float)
    feats, valid = {}, {}
    for name, (a, b, c) in ANGLES.items():
        ia, ib, ic = IDX[a], IDX[b], IDX[c]
        feats[name] = _angle(P[:, ia], P[:, ib], P[:, ic]) / ANGLE_SCALE
        valid[name] = vis[:, [ia, ib, ic]].min(axis=1) >= min_vis
    coords = _body_coords(P)
    body_ok = vis[:, [IDX["L_shoulder"], IDX["R_shoulder"],
                      IDX["L_hip"], IDX["R_hip"]]].min(axis=1) >= min_vis
    for p in POINTS:
        ok = body_ok & (vis[:, IDX[p]] >= min_vis)
        for k, ax in enumerate("xyz"[:P.shape[-1]]):
            feats[f"{p}_{ax}"] = coords[p][k]
            valid[f"{p}_{ax}"] = ok
    return resample_features(t, feats, valid, fps_out)
