import unittest
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication

from ui.clip_timeline import ClipTimeline
from ui.feet_timeline import VisibilityIntervals, VisibilityTask
from models.app_state import AppState
from views.clipping_page import ClippingPage


def pose(left=True, right=True):
    points = [SimpleNamespace(x=.5, y=.5, visibility=1., presence=1.) for _ in range(33)]
    points[27].visibility = 1. if left else 0.
    points[28].visibility = 1. if right else 0.
    return SimpleNamespace(pose_landmarks=[points])


class FeetTimelineTests(unittest.TestCase):
    def test_intervals_include_either_missing_foot_and_final_frame(self):
        intervals = VisibilityIntervals()
        for time, result in ((0, pose(False, False)), (40, pose(True, False)),
                             (80, pose()), (120, pose(False, True))):
            intervals.add(time, result)
        self.assertEqual(intervals.snapshot(), [(0, 80), (120, 160)])

    def test_worker_publishes_detection_and_can_be_cancelled(self):
        task = VisibilityTask(7, "video.mp4")
        output, finished = [], []
        task.signals.updated.connect(lambda generation, spans: output.append((generation, spans)))
        task.signals.finished.connect(lambda generation, done: finished.append((generation, done)))
        with patch("ui.feet_timeline.video_detector", return_value=nullcontext(object())), \
                patch("ui.feet_timeline.video_results", return_value=iter([
                    (0, pose(), "fps"), (50, pose(False, True), "fps"), (100, pose(), "fps")])):
            task.run()
        self.assertEqual(output[-1], (7, [(50, 100)]))
        self.assertEqual(finished, [(7, True)])
        cancelled = VisibilityTask(8, "video.mp4")
        cancelled.cancel()
        with patch("ui.feet_timeline.video_detector") as detector:
            cancelled.run()
        detector.assert_not_called()
        self.assertTrue(cancelled.done.is_set())

    def test_only_missing_interval_is_tinted(self):
        app = QApplication.instance() or QApplication([])
        timeline = ClipTimeline()
        timeline.resize(420, 88)
        timeline.set_duration(10000)
        timeline.set_range(0, 10000)
        timeline.set_missing_feet([(2000, 5000)])
        timeline.show()
        app.processEvents()
        image = timeline.grab().toImage()
        inside = image.pixelColor(150, 40)
        outside = image.pixelColor(250, 40)
        self.assertNotEqual(inside, outside)
        self.assertGreater(inside.red(), outside.red())
        self.assertLess(inside.blue(), outside.blue())
        timeline.close()

    def test_late_results_from_an_earlier_video_are_ignored(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            page = ClippingPage(AppState(Path(folder)), lambda _: None)
            page.visibility_generation = 2
            page.visibility_updated(1, [(0, 500)])
            self.assertEqual(page.timeline.missing_feet, [])
            page.visibility_updated(2, [(200, 400)])
            self.assertEqual(page.timeline.missing_feet, [(200, 400)])
            page.update_feet_badge(200)
            self.assertFalse(page.feet_badge.isHidden())
            page.update_feet_badge(400)
            self.assertTrue(page.feet_badge.isHidden())
            page.close()
