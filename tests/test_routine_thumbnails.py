import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from models.app_state import AppState, Routine
from ui.routine_thumbnails import checkpoint_thumbnail, square_thumbnail
from views.patient_page import PatientPage
from views.doctor_page import DoctorPage


class RoutineThumbnailTests(unittest.TestCase):
    def test_square_thumbnail_has_rounded_transparent_corners(self):
        app = QApplication.instance() or QApplication([])
        image = QImage(100, 80, QImage.Format.Format_RGB32)
        image.fill(QColor("red"))
        result = square_thumbnail(image).toImage()
        self.assertEqual(result.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(result.pixelColor(36, 36).name(), "#ff0000")

    def test_uses_representative_rep_checkpoint(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clip = root / "rep1.avi"
            writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
            self.assertTrue(writer.isOpened())
            for index in range(20):
                frame = np.full((48, 64, 3), (0, 0, 255) if index < 10 else (0, 255, 0), dtype=np.uint8)
                writer.write(frame)
            writer.release()
            representative = root / "routine.avi"
            shutil.copyfile(clip, representative)
            clip.with_suffix(".template").touch()
            routine = Routine("one", "Example", representative)
            profile = {"status": "ok", "turns": [{"timestamp_ms": 1200}]}
            with patch("ui.routine_thumbnails.PoseSequence.load", return_value=SimpleNamespace(metadata={"motion_profile": profile})):
                image = checkpoint_thumbnail(routine, [clip])
            self.assertIsNotNone(image)
            color = image.pixelColor(32, 24)
            self.assertGreater(color.green(), 200)
            self.assertLess(color.red(), 50)

    def test_missing_checkpoint_has_no_thumbnail(self):
        with TemporaryDirectory() as folder:
            clip = Path(folder) / "rep1.mp4"
            clip.write_bytes(b"video")
            routine = Routine("one", "Example", clip)
            self.assertIsNone(checkpoint_thumbnail(routine, [clip]))

    def test_thumbnail_appears_in_patient_list(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clips = root / "reps" / "one"
            clips.mkdir(parents=True)
            (clips / "rep1.mp4").write_bytes(b"video")
            state = AppState(root)
            state._routines["one"] = Routine("one", "Example", root / "demo.mp4")
            image = QImage(64, 48, QImage.Format.Format_RGB888)
            image.fill(QColor("green"))
            with patch("ui.routine_thumbnails.checkpoint_thumbnail", return_value=image), \
                    patch("views.patient_page.routine_problem", return_value=None):
                page = PatientPage(state, lambda _: None)
                for _ in range(100):
                    app.processEvents()
                    pixmap = page.items.itemWidget(page.items.item(0)).thumbnail.pixmap()
                    if pixmap is not None and not pixmap.isNull():
                        break
                    QTest.qWait(10)
                self.assertFalse(page.items.itemWidget(page.items.item(0)).thumbnail.pixmap().isNull())
                page.close()

    def test_thumbnail_appears_in_doctor_list(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clips = root / "reps" / "one"
            clips.mkdir(parents=True)
            (clips / "rep1.mp4").write_bytes(b"video")
            state = AppState(root)
            state._routines["one"] = Routine("one", "Example", root / "demo.mp4")
            image = QImage(64, 48, QImage.Format.Format_RGB888)
            image.fill(QColor("green"))
            with patch("ui.routine_thumbnails.checkpoint_thumbnail", return_value=image):
                page = DoctorPage(state, lambda _: None)
                row = page.items.itemWidget(page.items.item(0))
                for _ in range(100):
                    app.processEvents()
                    if row.thumbnail.pixmap() is not None and not row.thumbnail.pixmap().isNull():
                        break
                    QTest.qWait(10)
                self.assertEqual(row.thumbnail.pixmap().size().width(), 72)
                self.assertEqual(row.thumbnail.pixmap().size().height(), 72)
                page.close()
