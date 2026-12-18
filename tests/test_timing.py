import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from core.dtw import calculate_dtw
from core.pose_sequence import video_results
from core.timing import measured
from core.practice import Assessment
from core.practice_csv import export_practice_csv
from PyQt6.QtGui import QImage
from ui.clip_timeline import FrameTask
from ui.pose_preview import PoseWorker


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

    def test_camera_uses_relative_span_and_counts_inference(self):
        worker = PoseWorker()
        frame = QImage(8, 4, QImage.Format.Format_RGB888)
        frame.fill(0)
        with patch.object(worker.frames, "get", side_effect=[(frame, 300000), (frame, 300050)]), \
                patch.object(worker, "isInterruptionRequested", side_effect=[False, False, True]), \
                patch("ui.pose_preview.detect_rgb", side_effect=[None, None]), \
                patch("ui.pose_preview.image_joints", return_value={}):
            worker.live(None)
        report = json.loads(next(self.folder.glob("*.json")).read_text())
        self.assertEqual(report["parameters"]["capture_span_ms"], 50)
        self.assertEqual(report["stages"]["pose_inference"]["calls"], 2)
        self.assertEqual(report["stages"]["color_conversion"]["calls"], 2)

    def test_csv_workload_excludes_identifiers(self):
        routine = SimpleNamespace(dtw_threshold=0.3, name="private-name", routine_id="private-id")
        export_practice_csv(self.folder / "out.csv", routine, [Assessment(None), Assessment(.2)], 3, None)
        data = next(self.folder.glob("*.json")).read_text()
        self.assertNotIn("private", data)
        self.assertEqual(json.loads(data)["parameters"], {"rows": 2, "target": 3})

    @patch("ui.clip_timeline.cv2.VideoCapture")
    def test_timeline_counts_attempts_and_successes(self, capture):
        video = capture.return_value
        video.get.side_effect = [50, 25]
        video.read.side_effect = [(True, np.zeros((4, 6, 3), np.uint8))] * 9 + [(False, None)]
        FrameTask(1, "test").run()
        report = json.loads(next(self.folder.glob("*.json")).read_text())
        self.assertEqual(report["parameters"]["estimated_duration_ms"], 2000)
        self.assertEqual(report["parameters"]["thumbnails"], 9)
        self.assertEqual(report["stages"]["seek_decode"]["calls"], 10)

    def test_write_failure_preserves_original_error(self):
        with patch("core.timing._save") as save:
            with self.assertRaises(TypeError):
                calculate_dtw(None, None)
            self.assertEqual(save.call_args.args[0]["status"], "TypeError")
        with patch.object(Path, "mkdir", side_effect=PermissionError), self.assertLogs(level="ERROR"):
            self.assertEqual(measured("test")(lambda: 42)(), 42)
