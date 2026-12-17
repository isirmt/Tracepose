import unittest
from io import BytesIO
from types import SimpleNamespace

import numpy as np

from core.mediapipe_skeleton_extractor import BODY_JOINTS
from core.motion_profile import extract_motion_profile
from core.motion_tracker import MotionReference, MotionTracker
from core.pose_sequence import SCHEMA, PoseSequence, SequenceBuilder, motion_frame
from core.practice import assess


def cycle(*phases, step=50):
    # A phase maps arbitrary landmark IDs to three-dimensional displacements.
    times = np.arange(0, len(phases) * 1000 + 1, step, dtype=np.int64)
    shape = len(times), len(BODY_JOINTS)
    pose = np.zeros((*shape, 3), np.float32)
    for k, offsets in enumerate(phases):
        wave = np.sin(np.pi * np.clip(times / 1000 - k, 0, 1)) ** 2
        for joint, delta in offsets.items():
            pose[:, BODY_JOINTS.index(joint)] += wave[:, None] * np.array(delta)
    return PoseSequence(times, pose, np.ones(shape, np.float32), np.ones(shape, bool), SCHEMA.copy())


def replay(reference, sequence, speed=1):
    tracker = MotionTracker(reference)
    results = []
    for ms, frame in zip(sequence.timestamp_ms, sequence.motion_vectors()):
        result = tracker.update(round(ms / speed), frame)
        if result:
            results.append(result)
    return results


LEFT = {25: (0, -.6, .8), 27: (0, -.8, .6)}
RIGHT = {26: (0, -.6, .8), 28: (0, -.8, .6)}


class MotionTrackerTests(unittest.TestCase):
    def test_paired_cycle_accepts_either_start_but_requires_both_sides(self):
        demo = cycle(LEFT, RIGHT)
        self.assertEqual(len(extract_motion_profile(demo)["turns"]), 2)
        ref = MotionReference(demo)
        for a, b in [(LEFT, RIGHT), (RIGHT, LEFT)]:
            reps = replay(ref, cycle(a, b, a, b), speed=.75)
            self.assertEqual(len(reps), 2)
            for rep, trace in reps:
                self.assertEqual(len(rep.turns_ms), 2)
                self.assertLess(assess(ref, trace).distance, .12)
        for motions in [(LEFT,), (RIGHT, RIGHT), (LEFT, LEFT), ({**LEFT, **RIGHT},)]:
            self.assertEqual(replay(ref, cycle(*motions)), [])

    def test_three_unrelated_poses_must_occur_in_order(self):
        a, b, c = {15: (1, 0, 0)}, {14: (0, 0, .7)}, {28: (0, -.6, 0)}
        ref = MotionReference(cycle(a, b, c))
        self.assertIsNone(ref.mirror)
        self.assertEqual(len(replay(ref, cycle(a, b, c))), 1)
        self.assertEqual(replay(ref, cycle(c, b, a)), [])
        self.assertEqual(replay(ref, cycle(a, c)), [])

    def test_opposite_directions_of_one_joint(self):
        a, b = {16: (0, 0, .8)}, {16: (0, 0, -.8)}
        ref = MotionReference(cycle(a, b))
        self.assertEqual(len(replay(ref, cycle(a, b))), 1)
        self.assertEqual(replay(ref, cycle(b, a)), [])
        self.assertEqual(replay(ref, cycle(a, a)), [])
        self.assertEqual(replay(ref, cycle({16: (1, 0, 0)})), [])

    def test_second_pose_can_keep_the_first_joint_raised(self):
        seq = cycle({}, {16: (0, 1, 0)})
        seq.pose[6:18, BODY_JOINTS.index(15), 0] = 1
        seq.pose[18:34, BODY_JOINTS.index(15), 0] = .8
        ref = MotionReference(seq)
        self.assertEqual(len(ref.active), 2)
        self.assertEqual(len(replay(ref, seq)), 1)
        self.assertEqual(replay(ref, cycle({15: (1, 0, 0)})), [])

    def test_no_start_no_return_spike_and_lost_tracking(self):
        demo = cycle({15: (.9, 0, 0)})
        ref = MotionReference(demo)
        for missing in (slice(0, 9), slice(12, None), slice(12, 20)):
            seq = cycle({15: (.9, 0, 0)})
            seq.pose[missing] = np.nan
            self.assertEqual(replay(ref, seq), [])
        rest = cycle({})
        rest.pose[9] = demo.pose[10]
        self.assertEqual(replay(ref, rest), [])
        with self.assertRaises(ValueError):
            MotionReference(rest)

    def test_no_double_count_on_hold_or_stale_half_cycle(self):
        ref = MotionReference(cycle(LEFT))
        held = cycle(LEFT, LEFT)
        held.pose[10:31] = held.pose[10]
        self.assertEqual(len(replay(ref, held)), 1)
        ref = MotionReference(cycle(LEFT, RIGHT))
        self.assertEqual(replay(ref, cycle(LEFT, *([{}] * 7), RIGHT)), [])

    def test_dtw_requires_coverage_in_every_phase(self):
        ref = MotionReference(cycle(LEFT, RIGHT))
        _, trace = replay(ref, cycle(LEFT, RIGHT))[0]
        trace.values[6:10, 0] = np.nan
        partial = assess(ref, trace)
        self.assertIsNotNone(partial.distance)
        self.assertIn("3 of 4", partial.reason)
        trace.values[6:10, 2] = np.nan
        self.assertIsNone(assess(ref, trace).distance)

    def test_missing_floor_keeps_relative_motion_and_strict_squat_mask(self):
        points = [SimpleNamespace(x=.5, y=.5, visibility=1., presence=1.) for _ in range(33)]
        world = [SimpleNamespace(x=0., y=0., z=0.) for _ in range(33)]
        world[23].x, world[24].x = -.2, .2
        world[11].y = world[12].y = -1
        points[27].visibility = 0
        result = SimpleNamespace(pose_landmarks=[points], pose_world_landmarks=[world])
        builder = SequenceBuilder()
        for ms in range(0, 1001, 50):
            world[16].z = np.sin(np.pi * ms / 1000) ** 2
            builder.append(ms, result)
        seq = PoseSequence.load(BytesIO(builder.finish().to_bytes()))
        self.assertFalse(seq.valid.any())
        self.assertTrue(np.isnan(motion_frame(result)[6:8]).all())
        ref = MotionReference(seq)
        self.assertEqual(ref.joints, [16])
        self.assertEqual(len(replay(ref, seq)), 1)
