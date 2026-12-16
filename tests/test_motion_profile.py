import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from core.mediapipe_skeleton_extractor import BODY_JOINTS
from core.motion_profile import extract_motion_profile
from core.pose_sequence import PoseSequence, SCHEMA
from ui.pose_preview import PoseWorker
from views.clipping_page import TemplateWorker


def movement(joints, step=50, cycles=1):
    times = np.arange(0, 2001, step, dtype=np.int64)
    shape = len(times), len(BODY_JOINTS)
    xyz = np.zeros((*shape, 3), dtype=np.float32)
    # A smooth excursion with the same start and end.
    wave = np.sin(np.pi * cycles * times / 2000) ** 2
    for joint, offset in joints.items():
        xyz[:, BODY_JOINTS.index(joint)] = wave[:, None] * np.array(offset)
    return PoseSequence(times, xyz, np.ones(shape, np.float32), np.ones(shape, bool), SCHEMA.copy())


def hide(sequence, joint, frames):
    column = BODY_JOINTS.index(joint)
    sequence.pose[frames, column] = np.nan
    sequence.valid[frames, column] = False
    sequence.confidence[frames, column] = 0


class MotionProfileTests(unittest.TestCase):
    def test_bilateral_arm_raise_key_poses_and_timing(self):
        for step in (20, 50, 100):
            with self.subTest(step=step):
                seq = movement({13: (0, -0.5, 0), 14: (0, -0.5, 0),
                                15: (0, -1, 0), 16: (0, -1, 0)}, step)
                before = seq.pose.copy()
                profile = extract_motion_profile(seq)
                self.assertEqual(profile["joint_ids"], [13, 14, 15, 16])
                self.assertEqual(profile["root_ids"], [11, 12, 11, 12])
                self.assertEqual(profile["start"]["timestamp_ms"], 0)
                self.assertAlmostEqual(profile["turn"]["timestamp_ms"], 1000, delta=50)
                self.assertEqual(profile["turn"]["frame"], 1000 // step)
                self.assertEqual(profile["end"]["timestamp_ms"], 2000)
                self.assertLess(profile["turn"]["xyz"][2][1], -0.95)
                np.testing.assert_array_equal(seq.pose, before)
                json.dumps(profile, allow_nan=False)

    def test_unilateral_knee_raise_with_unrelated_occlusion(self):
        seq = movement({25: (0, -0.4, 0.2), 27: (0, -0.5, 0.3)})
        hide(seq, 16, slice(8, 32))
        hide(seq, 25, 20)  # 100 ms between valid points
        profile = extract_motion_profile(seq)
        self.assertEqual(profile["joint_ids"], [25, 27])
        self.assertEqual(profile["excluded_ids"], [16])
        self.assertTrue(np.isnan(seq.pose[20, BODY_JOINTS.index(25)]).all())

    def test_rigid_translation_does_not_activate_arms(self):
        seq = movement({j: (0, 0.6, 0) for j in BODY_JOINTS})
        self.assertEqual(extract_motion_profile(seq)["joint_ids"], [23, 24])

    def test_three_dimensional_motion_and_missing_endpoints(self):
        seq = movement({15: (0, 0, 1), 16: (1, 0, 0)})
        hide(seq, 15, 0)
        profile = extract_motion_profile(seq)
        self.assertEqual(profile["joint_ids"], [16])
        self.assertEqual(profile["excluded_ids"], [15])
        self.assertGreater(profile["turn"]["relative_xyz"][0][0], 0.95)

    def test_paused_turn_uses_middle_of_hold(self):
        seq = movement({})
        seq.pose[12:29, BODY_JOINTS.index(16), 0] = 1
        self.assertEqual(extract_motion_profile(seq)["turn"]["frame"], 20)

    def test_rejects_static_spike_incomplete_and_multiple_reps(self):
        noisy = movement({15: (0, 0.01, 0)})
        noisy.pose[20, BODY_JOINTS.index(15), 1] = 4
        incomplete = movement({})
        incomplete.pose[:, BODY_JOINTS.index(15), 1] = np.linspace(0, 1, len(incomplete.pose))
        repeated = movement({15: (0, 1, 0)}, cycles=2)
        missing = movement({16: (0, 0, 1)})
        for joint in BODY_JOINTS:
            hide(missing, joint, slice(10, 12))
        for seq in (movement({}), noisy, incomplete, repeated, missing):
            with self.subTest():
                profile = extract_motion_profile(seq)
                self.assertEqual(profile["status"], "unavailable")
                self.assertTrue(profile["reason"])
                self.assertNotIn("turn", profile)

    def test_template_roundtrip_and_legacy_compatibility(self):
        seq = movement({15: (0, 0, 1)})
        legacy = seq.to_bytes()
        worker = TemplateWorker("unused", None)
        with patch("views.clipping_page.extract_sequence", return_value=seq):
            worker.run()
        stored = PoseSequence.load(BytesIO(worker.template))
        old = PoseSequence.load(BytesIO(legacy))
        self.assertNotIn("motion_profile", old.metadata)
        self.assertEqual(stored.metadata["motion_profile"], extract_motion_profile(old))
        np.testing.assert_array_equal(stored.features(BODY_JOINTS), old.features(BODY_JOINTS))

    def test_analysis_failure_does_not_discard_template(self):
        worker = TemplateWorker("unused", None)
        with patch("views.clipping_page.extract_sequence", return_value=movement({})), \
                patch("views.clipping_page.extract_motion_profile", side_effect=RuntimeError), \
                self.assertLogs(level="ERROR"):
            worker.run()
        self.assertTrue(PoseSequence.load(BytesIO(worker.template)).valid.all())

    def test_review_reads_old_and_profiled_templates_without_writing(self):
        seq = movement({15: (0, 0, 1)})
        expected = extract_motion_profile(seq)
        with TemporaryDirectory() as directory, patch("ui.pose_preview.video_results", return_value=[]):
            path = Path(directory) / "clip.template"
            for cached in (False, True):
                if cached:
                    seq.metadata["motion_profile"] = expected
                original = seq.to_bytes()
                path.write_bytes(original)
                worker = PoseWorker("unused", path)
                seen = []
                worker.profiled.connect(seen.append)
                with patch("ui.pose_preview.extract_motion_profile", wraps=extract_motion_profile) as extract:
                    worker.analyze(None)
                    self.assertEqual(extract.call_count, 0 if cached else 1)
                self.assertEqual(seen, [expected])
                self.assertEqual(path.read_bytes(), original)
