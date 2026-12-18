import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from core.dtw import calculate_dtw
from core.pose_sequence import video_results
from core.timing import measured


class TimingTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, SIIT_TIMING_DIR=str(self.folder)))

    def test_nested_calls_and_distinct_files(self):
        @measured("comparison")
        def compare():
            a = np.ones((3, 2), np.float32)
            return calculate_dtw(a, a[:2])

        for _ in range(2):
            self.assertEqual(compare(), 0)
        files = list(self.folder.glob("*.json"))
        self.assertEqual(len(files), 2)
        for path in files:
            report = json.loads(path.read_text())
            child, = report["children"]
            self.assertGreaterEqual(report["elapsed_ms"], child["elapsed_ms"])
            self.assertEqual(child["parameters"], dict(reference_frames=3, patient_frames=2, features=2))

    @patch("core.pose_sequence.detect_rgb")
    @patch("core.pose_sequence.cv2.VideoCapture")
    def test_video_workload(self, capture, detect):
        video = capture.return_value
        video.get.side_effect = [25, 0, 80]
        frame = np.zeros((4, 6, 3), np.uint8)
        video.read.side_effect = [(True, frame)] * 3 + [(False, None)]
        measured("video")(lambda: list(video_results("test", None, stride=2)))()
        report = json.loads(next(self.folder.glob("*.json")).read_text())
        self.assertEqual(report["parameters"]["estimated_duration_ms"], 120)
        self.assertEqual(report["parameters"]["decoded_frames"], 3)
        self.assertEqual(report["stages"]["pose_inference"]["calls"], 2)

    def test_write_failure_preserves_original_error(self):
        with patch("core.timing._save") as save:
            with self.assertRaises(TypeError):
                calculate_dtw(None, None)
            self.assertEqual(save.call_args.args[0]["status"], "TypeError")
        with patch.object(Path, "mkdir", side_effect=PermissionError), self.assertLogs(level="ERROR"):
            self.assertEqual(measured("test")(lambda: 42)(), 42)
