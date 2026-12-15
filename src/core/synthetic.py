"""Simulated skeleton data, used to test the whole pipeline without any video.

A seated person performs elbow flexion with the right arm.  The same motion
can be "filmed" from any camera yaw (0 = front, 45 = oblique, 90 = side), which
lets us check how well 2D and 3D features cope with viewpoint changes.
"""
import numpy as np

# person frame (metres): x = person's right, y = up, z = forward
_BASE = {11: (-0.18, 0.50, 0.0), 12: (0.18, 0.50, 0.0),     # shoulders
         13: (-0.20, 0.20, 0.0), 15: (-0.20, -0.05, 0.0),   # left elbow, wrist (static)
         23: (-0.10, 0.0, 0.0), 24: (0.10, 0.0, 0.0),       # hips
         25: (-0.12, -0.05, 0.40), 26: (0.12, -0.05, 0.40),  # knees
         27: (-0.12, -0.50, 0.40), 28: (0.12, -0.50, 0.40),  # ankles
         0: (0.0, 0.70, 0.05)}                               # nose
ELBOW_R = np.array([0.20, 0.20, 0.0])
FOREARM = 0.25
THETA_REST = 170.0   # elbow angle at the start pose (degrees)


def elbow_profile(segments, fps, rng):
    """segments: ("rest", s) | ("rep", s, min_angle) | ("partial", s, min_angle).

    Returns the elbow angle per frame and the ground-truth completion time of
    every full repetition ("partial" movements are NOT repetitions).
    """
    angles, truth, now = [], [], 0.0
    for seg in segments:
        kind, dur = seg[0], seg[1]
        n = int(round(dur * fps))
        if kind == "rest":
            th = np.full(n, THETA_REST)
        else:
            phase = np.arange(n) / n
            th = THETA_REST - (THETA_REST - seg[2]) * 0.5 * (1 - np.cos(2 * np.pi * phase))
            if kind == "rep":
                truth.append(now + n / fps)
        angles.append(th)
        now += n / fps
    th = np.concatenate(angles)
    return th + rng.normal(0, 0.7, th.shape), truth


def synth_landmarks(segments, yaw_deg=0.0, fps=30.0, seed=0,
                    noise3d=0.008, noise2d=1.5):
    """Return (landmark dict, ground-truth completion times)."""
    rng = np.random.default_rng(seed)
    theta, truth = elbow_profile(segments, fps, rng)
    T = len(theta)
    P = np.zeros((T, 33, 3))
    for i in range(33):
        P[:, i] = _BASE.get(i, (0.0, 0.3, 0.0))
    phi = np.radians(180.0 - theta)
    P[:, 14] = ELBOW_R
    P[:, 16] = ELBOW_R + FOREARM * np.stack([0 * phi, -np.cos(phi), np.sin(phi)], axis=1)

    psi = np.radians(yaw_deg)                       # camera yaw about the vertical axis
    Xc = np.cos(psi) * P[..., 0] + np.sin(psi) * P[..., 2]
    Zc = -np.sin(psi) * P[..., 0] + np.cos(psi) * P[..., 2]
    Yc = P[..., 1]
    lm2d = np.stack([640 + 700 * Xc, 500 - 700 * Yc], axis=-1)
    lm2d += rng.normal(0, noise2d, lm2d.shape)
    lm3d = np.stack([Xc, -Yc, Zc], axis=-1)         # camera-aligned, y down (MediaPipe-like)
    lm3d += rng.normal(0, noise3d, lm3d.shape)
    lm = dict(lm2d=lm2d, lm3d=lm3d, vis=np.full((T, 33), 0.99),
              t=np.arange(T) / fps, fps=np.float64(fps))
    return lm, truth
