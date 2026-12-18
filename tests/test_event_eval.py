import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core import event_eval as ev
from core.event_annotator import annotate


class EventTest(unittest.TestCase):
    def test_maximize_pairs_before_minimizing_error(self):
        truth = [(0, 100), (100, 200)]
        predictions = [(0, 30), (50, 110)]
        self.assertEqual(list(ev.match(truth, predictions, 90)), [(0, 0), (1, 1)])
        events, summary = ev.evaluate(truth[:1], predictions, 90)
        self.assertEqual([e[1] for e in events], ["FP", "TP"])
        self.assertEqual(summary[-1], 10)

    def test_equal_counts_can_hide_misses(self):
        _, summary = ev.evaluate([(0, 100), (110, 200)], [(0, 90), (120, 300)], 10)
        self.assertEqual(summary[3:6], (1, 1, 1))
        self.assertEqual(summary[8:], (.5, 0, 10, -10))

    def test_empty(self):
        self.assertEqual(ev.evaluate([], [], 0)[1][6:], ("",)*6)
        self.assertEqual(ev.evaluate([], [(0, 100)], 0)[1][3:9], (0, 1, 0, 0, "", 0))
        self.assertEqual(ev.evaluate([(0, 100)], [], 0)[1][3:9], (0, 0, 1, "", 0, 0))

    def test_annotation_to_score(self):
        def frames(*args, **kwargs):
            for t in (0, 100, 200):
                yield t, np.zeros((10, 10, 3), np.uint8), "pts"

        with tempfile.TemporaryDirectory() as root, patch(
                "core.event_annotator.video_frames", frames), patch("core.event_annotator.cv2") as cv:
            folder = Path(root)
            path = folder / "ground_truth.csv"
            cv.getWindowProperty.return_value = 1
            cv.waitKeyEx.side_effect = map(ord, "sdtdeuewq")
            annotate(None, path)
            self.assertEqual(ev.read(path), [(0, 200)])
            ev.save(folder / "detections.csv", ev.DETECTION, [(0, "", 220, None, "missing")])
            ev.score(folder, [10, 20])
            with (folder / "summary.csv").open(encoding="utf-8-sig") as stream:
                self.assertEqual([r["tp"] for r in csv.DictReader(stream)], ["0", "1"])
