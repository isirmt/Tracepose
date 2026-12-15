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


def run_service():
    """Test the routine store + evaluation (service.py) with a blank video and simulated
    skeletons standing in for MediaPipe, so it needs neither a camera nor the pose model."""
    import os
    import tempfile

    import cv2

    from . import pose, service

    def blank_video(path, frames, fps=30):
        out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (320, 240))
        for _ in range(frames):
            out.write(np.zeros((240, 320, 3), np.uint8))
        out.release()

    class FakePose:
        lm = None

        def __init__(self, *a, **k):
            self.k = 0

        def process(self, frame, ts_ms):            # 30 fps video, every 2nd frame analysed
            i = self.k * 2
            self.k += 1
            lm = FakePose.lm
            return lm["lm2d"][i], lm["lm3d"][i], lm["vis"][i]

        def close(self):
            pass

    real, pose.PoseExtractor = pose.PoseExtractor, FakePose
    ok = True
    try:
        with tempfile.TemporaryDirectory() as tmp:
            store = service.RoutineStore(os.path.join(tmp, "routines"))
            demo, _ = synth_landmarks(DEMO, 0, seed=1)
            FakePose.lm = demo
            blank_video(os.path.join(tmp, "demo.mp4"), len(demo["t"]))
            routine = store.create("Elbow flexion", os.path.join(tmp, "demo.mp4"), goal=5)
            print(f"routine created: {routine.name}, features {routine.features}")
            test, truth = synth_landmarks(TEST, 45, seed=55)
            FakePose.lm = test
            n = len(test["t"])
            blank_video(os.path.join(tmp, "rec.mp4"), n)
            ev = service.evaluate_recording(store, routine.id, os.path.join(tmp, "rec.mp4"),
                                            duration_s=n / 30,
                                            clips_dir=os.path.join(tmp, "clips"))
            print(f"evaluation: counted {ev.counted}/{ev.goal}, match {ev.sync_pct}%, "
                  f"range {ev.range_pct}%, pace {ev.pace_pct}%, "
                  f"{len(os.listdir(os.path.join(tmp, 'clips')))} clips saved")
            ok = ev.counted == len(truth) and len(store.list()) == 1
            store.delete(routine.id)
            ok = ok and not store.list()
    finally:
        pose.PoseExtractor = real
    print("SERVICE TEST", "PASSED" if ok else "FAILED")
    return ok


if __name__ == "__main__":
    a = run()
    b = run_service()
    raise SystemExit(0 if (a and b) else 1)
