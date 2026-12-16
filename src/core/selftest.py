"""Self-test: runs the whole pipeline on simulated skeletons (no camera needed).

Demo: trainer does 5 elbow flexions, filmed from the front.
Test: a "patient" does 5 repetitions at different speeds and ranges of motion,
with rests and one incomplete movement (which must NOT be counted), filmed from
the front, oblique (45 deg) and side (90 deg).
"""
import numpy as np

from .counter import count_offline, simulate_live
from .evaluate import score
from .synthetic import synth_landmarks
from .template import register

DEMO = [("rest", 1.0)] + [("rep", 3.0, 45)] * 5 + [("rest", 1.0)]
TEST = [("rest", 2.0), ("rep", 3.4, 50), ("rep", 2.6, 45), ("rep", 4.0, 60),
        ("rest", 3.0), ("partial", 3.0, 130), ("rest", 2.0),
        ("rep", 3.0, 40), ("rep", 3.0, 40), ("rest", 1.5)]


def run(verbose=True):
    demo_lm, _ = synth_landmarks(DEMO, yaw_deg=0, seed=1)
    ok_3d = True
    print(f"{'mode':5s}{'yaw':>5s}{'true':>6s}{'pred':>6s}{'F1':>6s}{'offline times (s)':>40s}   live latency")
    for mode in ("2d", "3d"):
        tpl, _ = register(demo_lm, mode=mode)
        print(f"-- template {mode}: features {tpl.names}, duration {tpl.duration:.1f}s, "
              f"threshold {tpl.threshold:.2f}")
        for yaw in (0, 45, 90):
            lm, truth = synth_landmarks(TEST, yaw_deg=yaw, seed=10 + yaw)
            dets = count_offline(tpl, lm)
            m = score([d.end_t for d in dets], truth, tol=1.0)
            live, fps = simulate_live(tpl, lm)
            lat = [d.reported_t - d.end_t for d in live]
            times = ", ".join(f"{d.end_t:.1f}" for d in dets)
            print(f"{mode:5s}{yaw:5d}{len(truth):6d}{len(dets):6d}{m['f1']:6.2f}{times:>40s}"
                  f"   {np.mean(lat) if lat else float('nan'):.2f}s ({len(live)} live reps)")
            if mode == "3d" and (m["f1"] < 1.0 or len(live) != len(truth)):
                ok_3d = False
        if mode == "3d":
            print(f"   truth times: {', '.join(f'{x:.1f}' for x in truth)}")
    print("\nSELFTEST", "PASSED" if ok_3d else "FAILED (3D features should count all views correctly)")
    return ok_3d


def to_sequence(lm):
    """Push simulated world landmarks through the APP's own normalisation into a PoseSequence."""
    from types import SimpleNamespace

    from .mediapipe_skeleton_extractor import normalize_pose_3d
    from .pose_sequence import SCHEMA, PoseSequence

    poses = []
    for frame in lm["lm3d"]:
        world = [SimpleNamespace(x=p[0], y=p[1], z=p[2]) for p in frame]
        poses.append(normalize_pose_3d(world))
    pose = np.stack(poses).astype(np.float32)
    times = np.round(lm["t"] * 1000).astype(np.int64)
    n = len(times)
    return PoseSequence(times - times[0], pose, np.ones((n, 12), np.float32),
                        np.ones((n, 12), bool), dict(SCHEMA, time_source="synthetic"))


class ReplayPose:
    """Stands in for MediaPipe: replays the stored frames of a PoseSequence, one per call."""

    def __init__(self, sequence):
        self.sequence, self.k = sequence, 0

    def process(self, frame, ts_ms):
        k, self.k = self.k, self.k + 1
        return self.sequence.pose[k], self.sequence.confidence[k], {}

    def close(self):
        pass


def run_service():
    """Test the app-side path (service.py + live.py): the same simulated skeletons, but sent
    through the app's normalisation and PoseSequence like a real recording would be.
    Needs neither a camera nor the pose model."""
    from .features import landmarks_from_sequence
    from .live import LiveSession
    from .service import evaluate_landmarks
    from .template import register_sequence

    template, _ = register_sequence(to_sequence(synth_landmarks(DEMO, 0, seed=1)[0]))
    print(f"cycle template from a PoseSequence: features {template.names}, "
          f"{template.duration:.1f}s")
    ok = True
    for yaw in (0, 45, 90):
        lm, truth = synth_landmarks(TEST, yaw, seed=55 + yaw)
        sequence = to_sequence(lm)
        ev, dets = evaluate_landmarks(template, landmarks_from_sequence(sequence), "Elbow flexion", 5)
        m = score([d.end_t for d in dets], truth, tol=1.0)
        session = LiveSession(template, goal=len(truth), pose=ReplayPose(sequence))
        for t in sequence.timestamp_ms / 1000.0:
            session.process_frame(None, float(t))
        session.finish()
        print(f"yaw {yaw:2d}: offline {ev.counted}/{len(truth)} (F1 {m['f1']:.2f}, match "
              f"{ev.sync_pct}%, range {ev.range_pct}%, pace {ev.pace_pct}%), live {session.count}")
        ok = ok and ev.counted == len(truth) and m["f1"] == 1.0 and session.count == len(truth)
    capped = LiveSession(template, goal=3, pose=ReplayPose(sequence))
    for t in sequence.timestamp_ms / 1000.0:
        capped.process_frame(None, float(t))
    capped.finish()
    print(f"goal of 3: counting stopped at {capped.count} (goal reached: {capped.goal_reached})")
    ok = ok and capped.count == 3 and capped.goal_reached
    print("SERVICE TEST", "PASSED" if ok else "FAILED")
    return ok


if __name__ == "__main__":
    a = run()
    b = run_service()
    raise SystemExit(0 if (a and b) else 1)
