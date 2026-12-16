import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from core.pose_sequence import PoseSequence, SequenceBuilder, pose_frame, video_results
from models.app_state import AppState
from views.clipping_page import TemplateWorker


def detected(knee=0.0):
    points = [SimpleNamespace(x=.5, y=.5, presence=1., visibility=1.) for _ in range(33)]
    world = [SimpleNamespace(x=0., y=0., z=0.) for _ in range(33)]
    world[23].x, world[24].x = -.2, .2
    world[11].y = world[12].y = -1.
    world[25].x = knee
    return SimpleNamespace(pose_landmarks=[points], pose_world_landmarks=[world])


EMPTY = SimpleNamespace(pose_landmarks=[], pose_world_landmarks=[])


class MotionTests(unittest.TestCase):
    def test_short_gap_and_joint_order(self):
        builder = SequenceBuilder()
        builder.append(500, detected())
        builder.append(525, EMPTY)
        builder.append(600, detected(1.))
        seq = PoseSequence.load(BytesIO(builder.finish().to_bytes()))
        np.testing.assert_array_equal(seq.timestamp_ms, [0, 25, 100])
        self.assertEqual(seq.pose.shape, (3, 12, 3))
        features = seq.features([25, 23])
        np.testing.assert_allclose(features[1], [.25, 0, 0, -.2, 0, 0])
        self.assertTrue(np.isnan(seq.pose[1]).all())
        self.assertFalse(seq.valid[1].any())
        np.testing.assert_allclose(seq.features([25], rate_hz=20)[:, 0], [0, .5, 1])
        with self.assertRaisesRegex(ValueError, "Long gap"):
            seq.features([25], max_gap_ms=99)

    def test_visibility_and_anchors(self):
        result = detected()
        result.pose_landmarks[0][15].presence = .2
        result.pose_landmarks[0][16].x = 1
        pose, confidence = pose_frame(result)
        self.assertTrue(np.isnan(pose[4:6]).all())
        self.assertAlmostEqual(confidence[4], .2)
        self.assertTrue(np.isfinite(pose[8]).all())
        result.pose_landmarks[0][27].visibility = .49
        self.assertTrue(np.isnan(pose_frame(result)[0]).all())
        result = detected()
        result.pose_world_landmarks[0][24].x = -.2
        self.assertTrue(np.isnan(pose_frame(result)[0]).all())

    def test_no_extrapolation_or_silent_camera_gaps(self):
        builder = SequenceBuilder()
        builder.append(0, detected())
        with self.assertRaises(ValueError):
            builder.append(0, EMPTY)
        builder.append(201, detected())
        with self.assertRaisesRegex(ValueError, "Long gap"):
            builder.finish().features([25])
        builder.append(230, EMPTY)
        with self.assertRaisesRegex(ValueError, "endpoint"):
            builder.finish().features([25])

    @patch("core.pose_sequence.detect_rgb", return_value=EMPTY)
    @patch("core.pose_sequence.cv2.VideoCapture")
    def test_timestamp_fallback(self, capture, detect):
        video = capture.return_value
        video.get.side_effect = [25, 300, 300, 390]
        frame = np.zeros((2, 2, 3), np.uint8)
        video.read.side_effect = [(True, frame)] * 3 + [(False, None)]
        rows = list(video_results("test", None))
        self.assertEqual([(t, source) for t, _, source in rows],
                         [(0, "pts"), (40, "fps"), (90, "pts")])
        video.release.assert_called_once()

    def test_save_reload_delete(self):
        builder = SequenceBuilder()
        builder.append(0, detected())
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            state.registration.name = "Squat"
            path = state.new_clip_path()
            path.write_bytes(b"video")
            worker = TemplateWorker(path, None)
            with patch("views.clipping_page.extract_sequence", return_value=builder.finish()) as extract:
                worker.run()
                extract.assert_called_once_with(path)
            state.publish(path, worker.template)
            loaded = AppState(Path(folder))
            routine, = loaded.routines
            sequence = PoseSequence.load(routine.motion_template)
            self.assertTrue(sequence.valid.all())
            loaded.delete_routine(routine.routine_id)
            self.assertFalse(routine.motion_template.exists())

    def test_no_detection(self):
        builder = SequenceBuilder()
        builder.append(0, EMPTY)
        worker = TemplateWorker("unused", None)
        with patch("views.clipping_page.extract_sequence", return_value=builder.finish()):
            worker.run()
        self.assertIsNone(worker.template)
