import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from core.counter import count_offline, simulate_live
from core.dtw import Detection
from core.evaluate import match_events, score
from core.features import landmarks_from_sequence
from core.live import LiveSession
from core.motion_io import load_cycle_template, load_landmarks
from core.selftest import DEMO, TEST, ReplayPose, to_sequence
from core.service import evaluate_landmarks, evaluate_recording, sync_percent
from core.synthetic import synth_landmarks
from core.template import register, register_sequence


def play(session, sequence):
    for t in sequence.timestamp_ms / 1000.0:
        session.process_frame(None, float(t))
    session.finish()


class CountingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = to_sequence(synth_landmarks(DEMO, 0, seed=1)[0])
        cls.template, _ = register_sequence(cls.demo)

    def test_counts_only_complete_repetitions_from_every_viewpoint(self):
        for yaw in (0, 45, 90):
            lm, truth = synth_landmarks(TEST, yaw, seed=10 + yaw)      # includes a half movement
            sequence = to_sequence(lm)
            evaluation, found = evaluate_landmarks(self.template, landmarks_from_sequence(sequence), "x", 5)
            result = score([d.end_t for d in found], truth, tol=1.0)
            self.assertEqual((evaluation.counted, result["f1"]), (len(truth), 1.0), f"yaw {yaw}")

    def test_raw_landmarks_and_app_skeletons_agree(self):
        lm, truth = synth_landmarks(TEST, 45, seed=3)
        template, _ = register(synth_landmarks(DEMO, 0, seed=1)[0], mode="3d")
        self.assertEqual(len(count_offline(template, lm)), len(truth))

    def test_single_repetition_clip_becomes_the_template(self):
        one = to_sequence(synth_landmarks([("rest", 1.0), ("rep", 3.0, 45), ("rest", 1.0)], seed=1)[0])
        template, _ = register_sequence(one)
        self.assertAlmostEqual(template.duration, 3.0, delta=0.8)
        lm, truth = synth_landmarks(TEST, 0, seed=4)
        self.assertEqual(len(count_offline(template, landmarks_from_sequence(to_sequence(lm)))), len(truth))

    def test_clip_without_movement_is_rejected(self):
        still = to_sequence(synth_landmarks([("rest", 4.0)], seed=1)[0])
        with self.assertRaises(ValueError):
            register_sequence(still)

    def test_live_counting_stops_at_the_goal_and_flags_fast_repetitions(self):
        lm, truth = synth_landmarks(TEST, 45, seed=5)
        sequence = to_sequence(lm)
        full = LiveSession(self.template, goal=len(truth), pose=ReplayPose(sequence))
        play(full, sequence)
        self.assertEqual((full.count, full.goal_reached, full.to_go), (len(truth), True, 0))
        capped = LiveSession(self.template, goal=2, min_rep_s=100.0, pose=ReplayPose(sequence))
        events = []
        for t in sequence.timestamp_ms / 1000.0:
            events += capped.process_frame(None, float(t))
        self.assertEqual([e.n for e in events], [1, 2])
        self.assertTrue(all(e.too_fast for e in events))
        self.assertEqual([e.goal_reached for e in events], [False, True])

    def test_live_replay_matches_offline_and_reports_latency(self):
        lm, truth = synth_landmarks(TEST, 0, seed=6)
        live, fps = simulate_live(self.template, landmarks_from_sequence(to_sequence(lm)))
        self.assertEqual(len(live), len(truth))
        self.assertTrue(all(0 <= d.reported_t - d.end_t < 1.5 for d in live))

    def test_files_the_app_writes_can_be_loaded(self):
        lm, truth = synth_landmarks(TEST, 0, seed=7)
        with tempfile.TemporaryDirectory() as tmp:
            routine = Path(tmp) / "routine-abc.template"            # what the doctor's Save writes
            routine.write_bytes(self.demo.to_bytes())
            from_routine = load_cycle_template(routine)
            self.assertEqual(from_routine.names, self.template.names)
            self.template.save(str(Path(tmp) / "saved"))
            reloaded = load_cycle_template(Path(tmp) / "saved.npz")
            np.testing.assert_allclose(reloaded.data, self.template.data)
            recording = Path(tmp) / "patient.pose.npz"
            recording.write_bytes(to_sequence(lm).to_bytes())
            self.assertEqual(len(count_offline(from_routine, load_landmarks(recording))), len(truth))
            with self.assertRaises(ValueError):
                load_cycle_template(Path(tmp) / "missing.template")
            with self.assertRaises(ValueError):
                evaluate_recording(None, recording)                  # "Video only" routine

    def test_evaluation_summary(self):
        lm, truth = synth_landmarks(TEST, 0, seed=8)
        evaluation, _ = evaluate_landmarks(self.template, landmarks_from_sequence(to_sequence(lm)), "Elbow", 10)
        self.assertEqual((evaluation.routine, evaluation.goal, evaluation.counted), ("Elbow", 10, len(truth)))
        self.assertEqual([r.n for r in evaluation.reps], list(range(1, len(truth) + 1)))
        self.assertGreater(evaluation.sync_pct, 80)
        self.assertEqual(sync_percent(0.0, 0.3), 100)
        self.assertEqual(sync_percent(0.3, 0.3), 50)
        self.assertEqual(sync_percent(9.0, 0.3), 0)


class MetricTests(unittest.TestCase):
    def test_event_matching_is_one_to_one_within_tolerance(self):
        self.assertEqual(match_events([1.0, 1.3], [1.1], 0.5), [(0, 0)])      # the closer one wins
        result = score([1.0, 5.0, 9.0], [1.2, 5.1], tol=0.5)
        self.assertEqual((result["tp"], result["fp"], result["fn"], result["count_err"]), (2, 1, 0, 1))
        self.assertEqual(score([], [])["f1"], 1.0)                           # nothing expected, nothing found
        self.assertEqual(score([], [1.0])["recall"], 0.0)


class ClipTests(unittest.TestCase):
    def test_repetition_clips_are_written(self):
        from core.clips import save_repetition_clips
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "patient.mp4"
            out = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
            for _ in range(90):
                out.write(np.zeros((48, 64, 3), np.uint8))
            out.release()
            found = [Detection(0.2, 1.0, 0.1, 1.0), Detection(1.5, 2.5, 0.1, 1.0)]
            paths = save_repetition_clips(video, found, Path(tmp) / "clips")
            self.assertEqual([Path(p).name for p in paths], ["rep-01.mp4", "rep-02.mp4"])
            self.assertTrue(all(Path(p).stat().st_size > 0 for p in paths))


if __name__ == "__main__":
    unittest.main()
