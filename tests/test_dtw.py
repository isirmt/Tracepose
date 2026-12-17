import unittest
from pathlib import Path

import numpy as np

from core.dtw import calculate_dtw
from core.selftest import DEMO, TEST, to_sequence
from core.synthetic import synth_landmarks

SQUAT = Path(__file__).resolve().parents[1] / "dataset" / "raw_videos" / "squats" / "Squat 1.mp4"


def stretch(x, factor):
    """The same movement played `factor` times slower (>1) or faster (<1)."""
    n = round(len(x) * factor)
    source = np.linspace(0, len(x) - 1, n)
    return np.stack([np.interp(source, np.arange(len(x)), x[:, k]) for k in range(x.shape[1])],
                    axis=1).astype(np.float32)


def wave(frames=90, columns=9, amplitude=1.0):
    t = np.linspace(0, 2 * np.pi, frames)[:, None]
    return (amplitude * np.sin(t + np.arange(columns))).astype(np.float32)


class CalculateDtwTests(unittest.TestCase):
    def test_identical_series_have_zero_distance(self):
        x = wave()
        self.assertEqual(calculate_dtw(x, x), 0.0)

    def test_hand_computed_values(self):
        self.assertEqual(calculate_dtw(np.array([[0], [1], [2]], dtype=np.float32), np.array([[0], [1], [1], [2]], dtype=np.float32)), 0.0)
        self.assertEqual(calculate_dtw(np.array([[0.], [0.]], dtype=np.float32), np.array([[1.]], dtype=np.float32)), 1.0)
        self.assertEqual(calculate_dtw(np.array([[0., 0.]], dtype=np.float32), np.array([[3., 4.]], dtype=np.float32)), 5.0)

    def test_tie_breaking_depends_on_input_order(self):
        a = np.array([[0], [2], [0]], dtype=np.float32)
        b = np.array([[0], [1], [0], [2]], dtype=np.float32)
        self.assertAlmostEqual(calculate_dtw(a, b), 0.6)
        self.assertAlmostEqual(calculate_dtw(b, a), 0.75)

    def test_requires_float32_numpy_arrays(self):
        valid = wave()
        for bad in (valid.tolist(), valid.astype(np.float64), valid.astype(np.int32)):
            with self.subTest(type=type(bad), dtype=getattr(bad, 'dtype', None)):
                with self.assertRaises(TypeError):
                    calculate_dtw(valid, bad)
                with self.assertRaises(TypeError):
                    calculate_dtw(bad, valid)

    def test_symmetric_and_returns_a_float(self):
        a, b = wave(90), stretch(wave(90, amplitude=0.7), 1.6)
        distance = calculate_dtw(a, b)
        self.assertIs(type(distance), float)
        self.assertAlmostEqual(distance, calculate_dtw(b, a))

    def test_speed_changes_cost_far_less_than_a_different_movement(self):
        x = wave()
        different = wave(amplitude=0.3)
        for factor in (0.5, 0.75, 1.5, 2.0):
            self.assertLess(calculate_dtw(x, stretch(x, factor)), 0.1 * calculate_dtw(x, different))

    def test_distance_does_not_grow_with_recording_length(self):
        x = wave(60)
        near = calculate_dtw(x, stretch(x, 4.0) + 0.05)
        self.assertLess(near, 0.5)

    def test_rejects_unusable_input(self):
        x = wave()
        missing = x.copy()
        missing[5, 2] = np.nan
        for bad in (missing, np.zeros((0, 9), dtype=np.float32), np.zeros((10, 6), dtype=np.float32), np.zeros(10, dtype=np.float32), np.zeros((10, 9, 1), dtype=np.float32)):
            with self.assertRaises(ValueError):
                calculate_dtw(x, bad)
            with self.assertRaises(ValueError):
                calculate_dtw(bad, x)

    def test_handoff_scenario_with_pose_sequences(self):
        """Doctor's slow repetition vs. patient repetitions, selected like the handoff does."""
        joints = [12, 14, 16]                                   # right shoulder, elbow, wrist
        def clip(segments, seed):                               # low sensor noise: test the DTW, not the noise
            return to_sequence(synth_landmarks(segments, seed=seed, noise3d=0.001)[0])

        reference = clip([("rest", 1.0), ("rep", 3.0, 45), ("rest", 1.0)], 1)
        slow = clip([("rest", 1.0), ("rep", 4.5, 45), ("rest", 1.0)], 2)
        partial = clip([("rest", 1.0), ("partial", 3.0, 130), ("rest", 1.0)], 3)
        x, same, other = (s.features(joints, rate_hz=30) for s in (reference, slow, partial))
        self.assertEqual((x.shape[1], x.dtype), (9, np.float32))
        self.assertEqual(calculate_dtw(x, x), 0.0)
        self.assertLess(calculate_dtw(x, same), calculate_dtw(x, other) / 3)

    @unittest.skipUnless(SQUAT.is_file(), "sample video not in this checkout")
    def test_sample_video_compared_with_itself_and_at_other_speeds(self):
        from core.pose_sequence import extract_sequence
        x = extract_sequence(SQUAT).features([23, 25, 27], rate_hz=30)
        self.assertEqual(calculate_dtw(x, x), 0.0)
        for factor in (0.5, 2.0):
            self.assertLess(calculate_dtw(x, stretch(x, factor)), 0.05)


if __name__ == "__main__":
    unittest.main()

# import unittest

# import numpy as np

# from core.dtw import calculate_dtw


# def x_frames(*values):
#     frames = np.zeros((len(values), 3), dtype=np.float32)
#     frames[:, 0] = values
#     return frames


# class DtwTests(unittest.TestCase):
#     def test_identical_and_repeated_frames(self):
#         reference = x_frames(0, 1, 0)
#         self.assertEqual(calculate_dtw(reference, reference), 0.0)
#         self.assertEqual(calculate_dtw(reference, x_frames(0, 0, 1, 1, 0)), 0.0)

#     def test_minimum_cost_then_path_length(self):
#         cases = [
#             ([0, 1, 0], [0, 2, 0], 1 / 3),
#             ([0], [1, 3], 2.0),
#             ([0, 0], [0, 1], 1 / 2),  # Equal cost, shorter path wins.
#             ([0, 2, 2, 0], [0, 0, 2, 1], 1 / 5),  # Warping adds a pair.
#         ]
#         for left, right, expected in cases:
#             with self.subTest(left=left, right=right):
#                 x, y = x_frames(*left), x_frames(*right)
#                 self.assertAlmostEqual(calculate_dtw(x, y), expected)
#                 self.assertAlmostEqual(calculate_dtw(y, x), expected)

#     def test_euclidean_distance_and_input_preservation(self):
#         x = x_frames(0)
#         y = np.array([[3, 4, 0]], dtype=np.float32)
#         x_before, y_before = x.copy(), y.copy()
#         result = calculate_dtw(x, y)
#         self.assertIsInstance(result, float)
#         self.assertEqual(result, 5.0)
#         np.testing.assert_array_equal(x, x_before)
#         np.testing.assert_array_equal(y, y_before)

#     def test_shared_path_for_two_joints(self):
#         # Each joint alone matches perfectly, but the peaks must coincide.
#         joint = x_frames(0, 1, 0)
#         reference = np.hstack((joint, joint))
#         patient = np.hstack((x_frames(0, 1, 0, 0), x_frames(0, 0, 1, 0)))
#         self.assertAlmostEqual(calculate_dtw(reference, patient), 2 / 4)

#     def test_distance_uses_double_precision(self):
#         limit = float(np.finfo(np.float32).max)
#         self.assertEqual(calculate_dtw(x_frames(limit), x_frames(-limit)), 2 * limit)

#     def test_invalid_inputs_on_either_side(self):
#         valid = x_frames(0, 1)
#         cases = [
#             (valid.tolist(), TypeError),
#             (valid.astype(np.float64), TypeError),
#             (valid.astype(np.int32), TypeError),
#             (valid[:0], ValueError),
#             (valid[:, :0], ValueError),
#             (valid[0], ValueError),
#             (valid[None], ValueError),
#             (valid[:, :2], ValueError),
#             (x_frames(0, np.nan), ValueError),
#             (x_frames(np.inf), ValueError),
#             (x_frames(-np.inf), ValueError),
#         ]
#         for invalid, error in cases:
#             with self.subTest(invalid=invalid):
#                 with self.assertRaises(error):
#                     calculate_dtw(invalid, valid)
#                 with self.assertRaises(error):
#                     calculate_dtw(valid, invalid)
