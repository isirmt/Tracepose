import unittest

import numpy as np
from PyQt6.QtWidgets import QApplication

from ui.pose_preview import LivePreview, PoseView


class LivePreviewMirrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_live_image_and_pose_are_mirrored_without_changing_input(self):
        frame = np.zeros((40, 80, 3), dtype=np.uint8)
        frame[:, :40] = (255, 0, 0)
        original = frame.copy()
        joints = {11: (0.25, 0.5)}
        live, review = LivePreview(), PoseView()
        for view in (live, review):
            view.picture.resize(80, 40)
            view.display(frame, joints)
        live_image = live.picture.pixmap().toImage()
        review_image = review.picture.pixmap().toImage()
        self.assertEqual(live_image, review_image.mirrored(True, False))
        np.testing.assert_array_equal(frame, original)
        self.assertEqual(joints, {11: (0.25, 0.5)})


if __name__ == "__main__":
    unittest.main()
