import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from core.compare_recordings import controls, interval_features, load_recording
from core.pose_sequence import PoseSequence, SCHEMA


class RecordingTests(unittest.TestCase):
    def setUp(self):
        times = np.array([0, 50, 100, 150, 200], dtype=np.int64)
        pose = np.zeros((5, 12, 3), dtype=np.float32)
        pose[:, 6, 0] = times
        self.sequence = PoseSequence(times, pose, np.ones((5, 12), np.float32),
                                     np.ones((5, 12), bool), SCHEMA.copy())

    def test_template_and_video_share_feature_settings(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "clip.template"
            path.write_bytes(self.sequence.to_bytes())
            template = load_recording(path)
        with patch("core.compare_recordings.extract_sequence", return_value=self.sequence):
            video = load_recording(Path("clip.mp4"))
        x = interval_features(template, (50, 150), [24, 23])
        y = interval_features(video, (50, 150), [24, 23])
        np.testing.assert_array_equal(x, y)
        self.assertEqual(x.shape, (4, 6))
        np.testing.assert_allclose(x[:, 3], np.linspace(50, 150, 4))
        self.assertEqual(video.timestamp_ms[1], 50)

    def test_missing_data_only_matters_inside_selected_interval(self):
        self.sequence.valid[:2, 6] = False
        self.sequence.pose[:2, 6] = np.nan
        with self.assertRaisesRegex(ValueError, "Missing endpoint"):
            interval_features(self.sequence, None, [23])
        x = interval_features(self.sequence, (100, 200), [23])
        self.assertEqual(len(x), 4)

    def test_long_gap_is_not_interpolated(self):
        self.sequence.valid[1:3, 6] = False
        self.sequence.pose[1:3, 6] = np.nan
        with self.assertRaisesRegex(ValueError, "Long gap"):
            interval_features(self.sequence, (0, 200), [23])

    def test_invalid_intervals(self):
        for bounds in [(-1, 50), (50, 201), (100, 50), (50, 50), (1, 51)]:
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                interval_features(self.sequence, bounds, [23])

    def test_controls_preserve_starting_position(self):
        x = np.array([[1], [3], [1]], dtype=np.float32)
        samples = dict(controls(x))
        np.testing.assert_array_equal(samples["synthetic_half_speed"][:, 0], [1, 2, 3, 2, 1])
        np.testing.assert_array_equal(samples["synthetic_half_displacement"][:, 0], [1, 2, 1])
        np.testing.assert_array_equal(x[:, 0], [1, 3, 1])
