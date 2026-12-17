import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication

from core.squat import SquatDetector, SquatTracker
from models.app_state import AppState, Routine
from views.patient_page import PatientPage


def pose(y):
    # Both hips remain visible even when a full 3D pose is unavailable.
    points = [SimpleNamespace(x=0.5, y=y, visibility=1.0, presence=1.0)] * 33
    return SimpleNamespace(pose_landmarks=[points], pose_world_landmarks=[])


STAND = [0.5] * 20
SQUAT = [0.53, 0.56, 0.59] + [0.6] * 8 + [0.59, 0.56, 0.53] + [0.5] * 8


def detect(values, step=50):
    detector = SquatDetector()
    return [rep for i, y in enumerate(values) if (rep := detector.update(i * step, y))]


class SquatTests(unittest.TestCase):
    def test_single_and_consecutive_repetitions(self):
        for step in (33, 50, 100):
            with self.subTest(step=step):
                a, b = detect(STAND + SQUAT * 2, step)
                self.assertLess(a.start_ms, a.bottom_ms)
                self.assertLess(a.bottom_ms, a.end_ms)
                self.assertLessEqual(a.end_ms, b.start_ms)

    def test_slow_and_shallow_attempts(self):
        descent = [0.5 + i * 0.001 for i in range(70)]
        self.assertEqual(len(detect(STAND + descent + descent[::-1] + STAND)), 1)

    def test_holds_noise_and_incomplete_motion(self):
        self.assertFalse(detect(STAND + [0.51, 0.49] * 40 + [0.65] + STAND))
        # Include a lead-in in the captured sequence, not in the minimum duration.
        self.assertFalse(detect(STAND + [0.60] * 6 + STAND))
        self.assertFalse(detect(STAND + [0.54] * 15 + STAND))
        self.assertFalse(detect(STAND + [0.6] * 20))
        self.assertEqual(len(detect(STAND + [0.6] * 80 + STAND)), 1)
        self.assertFalse(detect(STAND + [0.6] * 400 + STAND))

    def test_missing_hips_and_capture_stall(self):
        self.assertEqual(len(detect(STAND + [0.6] * 10 + [None] * 2 + STAND)), 1)
        self.assertFalse(detect(STAND + [0.6] * 10 + [None] * 10 + STAND))
        detector = SquatDetector()
        for i, y in enumerate(STAND + [0.6] * 10):
            detector.update(i * 50, y)
        self.assertIsNone(detector.update(2200, 0.5))
        self.assertIsNone(detector.standing_y)
        with self.assertRaises(ValueError):
            detector.update(2200, 0.5)

    def test_capture_bounds_and_missing_3d_preserved(self):
        tracker = SquatTracker()
        events = [event for i, y in enumerate(STAND + SQUAT * 2)
                  if (event := tracker.append(1000 + i * 67, pose(y)))]
        self.assertEqual(len(events), 2)
        for rep, sequence in events:
            self.assertEqual(sequence.timestamp_ms[0], 0)
            self.assertEqual(sequence.timestamp_ms[-1], rep.end_ms - rep.start_ms)
            self.assertFalse(sequence.valid.any())
            with self.assertRaisesRegex(ValueError, "Missing endpoint"):
                sequence.features([23, 24])
        self.assertLessEqual(len(tracker.lead_in), 4)
        self.assertIsNone(tracker.builder)


class PatientCounterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_camera_starts_after_selection_and_stops_on_back(self):
        with TemporaryDirectory() as folder, patch("ui.camera_preview.QMediaDevices") as devices, \
                patch("ui.camera_preview.QCamera") as camera, \
                patch("ui.camera_preview.QMediaCaptureSession"), \
                patch("ui.pose_preview.video_detector"), \
                patch("views.patient_page.routine_problem", return_value=None):
            devices.defaultVideoInput.return_value.isNull.return_value = False
            state = AppState(Path(folder))
            routine = Routine("one", "Demo", Path(folder) / "demo.mp4", exercise="other")
            state._routines[routine.routine_id] = routine
            clips = Path(folder) / "reps" / routine.routine_id
            clips.mkdir(parents=True)
            (clips / "rep1.mp4").write_bytes(b"video")
            page = PatientPage(state, lambda _: None)
            self.addCleanup(page.close)
            page.show()
            self.assertIs(page.stack.currentWidget(), page.selection)
            self.assertIsNone(page.camera_preview.worker)
            page.items.setCurrentRow(0)
            self.assertIs(page.stack.currentWidget(), page.practice)
            worker = page.camera_preview.worker
            self.assertIsNotNone(worker)
            page.practice_back.click()
            self.assertIs(page.stack.currentWidget(), page.selection)
            self.assertFalse(worker.isRunning())
            camera.return_value.stop.assert_called_once()
            self.assertIsNone(page.routine)
