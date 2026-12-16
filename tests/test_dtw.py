import unittest

import numpy as np

from core.dtw import calculate_dtw


def x_frames(*values):
    frames = np.zeros((len(values), 3), dtype=np.float32)
    frames[:, 0] = values
    return frames


class DtwTests(unittest.TestCase):
    def test_identical_and_repeated_frames(self):
        reference = x_frames(0, 1, 0)
        self.assertEqual(calculate_dtw(reference, reference), 0.0)
        self.assertEqual(calculate_dtw(reference, x_frames(0, 0, 1, 1, 0)), 0.0)

    def test_minimum_cost_then_path_length(self):
        cases = [
            ([0, 1, 0], [0, 2, 0], 1 / 3),
            ([0], [1, 3], 2.0),
            ([0, 0], [0, 1], 1 / 2),  # Equal cost, shorter path wins.
            ([0, 2, 2, 0], [0, 0, 2, 1], 1 / 5),  # Warping adds a pair.
        ]
        for left, right, expected in cases:
            with self.subTest(left=left, right=right):
                x, y = x_frames(*left), x_frames(*right)
                self.assertAlmostEqual(calculate_dtw(x, y), expected)
                self.assertAlmostEqual(calculate_dtw(y, x), expected)

    def test_euclidean_distance_and_input_preservation(self):
        x = x_frames(0)
        y = np.array([[3, 4, 0]], dtype=np.float32)
        x_before, y_before = x.copy(), y.copy()
        result = calculate_dtw(x, y)
        self.assertIsInstance(result, float)
        self.assertEqual(result, 5.0)
        np.testing.assert_array_equal(x, x_before)
        np.testing.assert_array_equal(y, y_before)

    def test_shared_path_for_two_joints(self):
        # Each joint alone matches perfectly, but the peaks must coincide.
        joint = x_frames(0, 1, 0)
        reference = np.hstack((joint, joint))
        patient = np.hstack((x_frames(0, 1, 0, 0), x_frames(0, 0, 1, 0)))
        self.assertAlmostEqual(calculate_dtw(reference, patient), 2 / 4)

    def test_distance_uses_double_precision(self):
        limit = float(np.finfo(np.float32).max)
        self.assertEqual(calculate_dtw(x_frames(limit), x_frames(-limit)), 2 * limit)

    def test_invalid_inputs_on_either_side(self):
        valid = x_frames(0, 1)
        cases = [
            (valid.tolist(), TypeError),
            (valid.astype(np.float64), TypeError),
            (valid.astype(np.int32), TypeError),
            (valid[:0], ValueError),
            (valid[:, :0], ValueError),
            (valid[0], ValueError),
            (valid[None], ValueError),
            (valid[:, :2], ValueError),
            (x_frames(0, np.nan), ValueError),
            (x_frames(np.inf), ValueError),
            (x_frames(-np.inf), ValueError),
        ]
        for invalid, error in cases:
            with self.subTest(invalid=invalid):
                with self.assertRaises(error):
                    calculate_dtw(invalid, valid)
                with self.assertRaises(error):
                    calculate_dtw(valid, invalid)
