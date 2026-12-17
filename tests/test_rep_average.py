import unittest
from io import BytesIO

import numpy as np

from core.pose_sequence import SCHEMA, PoseSequence
from core.rep_average import average_reps


def rep(duration, depth=1.0):
    t = np.arange(0, duration + 1, 40, dtype=np.int64)
    pose = np.tile(np.arange(36, dtype=np.float32).reshape(12, 3) / 20, (len(t), 1, 1))
    pose[:, 4, 1] += (depth * np.sin(np.pi * t / t[-1])).astype(np.float32)  # left wrist
    return PoseSequence(t, pose, np.ones((len(t), 12), np.float32),
                        np.ones((len(t), 12), bool), dict(SCHEMA))


class RepAverage(unittest.TestCase):
    def test_average(self):
        template, closest = average_reps([rep(2000, .8), rep(4000, 1.0), rep(3000, 1.2)])
        result = PoseSequence.load(BytesIO(template))
        self.assertEqual(len(result.timestamp_ms), 101)
        self.assertEqual(result.timestamp_ms[-1], 3000)  # median duration
        self.assertEqual(result.metadata["rep_count"], 3)
        self.assertEqual(closest, 1)
        peak = result.pose[:, 4, 1].max() - result.pose[0, 4, 1]
        self.assertAlmostEqual(float(peak), 1.0, delta=.1)  # range is not stretched
        self.assertEqual(result.metadata["motion_profile"]["status"], "ok")
