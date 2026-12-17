import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox

from models.app_state import AppState, Routine
from ui.button import Button
from views.doctor_page import DoctorPage


class DoctorRoutineRowTests(unittest.TestCase):
    def test_bulk_delete_only_missing_reps_without_layout_shift(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = AppState(root)
            template = root / "valid.template"
            template.write_bytes(b"template")
            valid = Routine("valid", "Valid", root / "valid.mp4", template)
            invalid = Routine("invalid", "Missing", root / "invalid.mp4")
            no_template = Routine("no-template", "No motion", root / "no-template.mp4")
            validator = patch("core.routine_validation.PoseSequence.load", return_value=SimpleNamespace(metadata={}))
            validator.start()
            self.addCleanup(validator.stop)
            for routine in (valid, invalid, no_template):
                routine.video_path.write_bytes(routine.routine_id.encode())
                state._routines[routine.routine_id] = routine
            clips = root / "reps" / valid.routine_id
            clips.mkdir(parents=True)
            (clips / "rep1.mp4").write_bytes(b"valid")
            incomplete_clips = root / "reps" / no_template.routine_id
            incomplete_clips.mkdir(parents=True)
            (incomplete_clips / "rep1.mp4").write_bytes(b"no-template")
            page = DoctorPage(state, lambda _: None)
            page.resize(1000, 700)
            page.show()
            app.processEvents()
            self.assertTrue(page.remove_invalid.isVisible())
            original_geometry = page.items.geometry()
            with patch("views.doctor_page.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
                page.remove_invalid.click()
            self.assertEqual(len(state.routines), 3)
            with patch("views.doctor_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                page.remove_invalid.click()
            app.processEvents()
            self.assertEqual([r.routine_id for r in state.routines], ["valid"])
            self.assertTrue(valid.video_path.exists())
            self.assertFalse(invalid.video_path.exists())
            self.assertFalse(no_template.video_path.exists())
            self.assertTrue(page.remove_invalid.isHidden())
            self.assertEqual(page.items.geometry(), original_geometry)
            page.close()

    def test_row_opens_reps_and_delete_remains_separate(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as directory:
            state = AppState(Path(directory))
            routine = Routine("one", "Example", Path(directory) / "video.mp4")
            state._routines[routine.routine_id] = routine
            clips = Path(directory) / "reps" / routine.routine_id
            clips.mkdir(parents=True)
            (clips / "rep1.mp4").write_bytes(b"video")
            page = DoctorPage(state, lambda _: None)
            page.resize(800, 600)
            page.show()
            app.processEvents()
            row = page.items.itemWidget(page.items.item(0))
            delete = row.findChild(Button, "removeRoutineButton")
            warning = next(label for label in row.findChildren(QLabel) if label.text() == "Data Wrong")
            self.assertIn("Motion data is missing", warning.toolTip())
            with patch.object(page, "view_reps") as review, patch.object(page, "remove") as remove:
                QTest.mouseMove(row, QPoint(5, 5))
                app.processEvents()
                self.assertTrue(row.review_hint.isVisible())
                QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
                review.assert_called_once_with(routine)
                QTest.mouseClick(delete, Qt.MouseButton.LeftButton)
                remove.assert_called_once_with(routine)
                review.assert_called_once_with(routine)
                hint_position = row.review_hint.mapTo(row, row.review_hint.rect().center())
                QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=hint_position)
                self.assertEqual(review.call_count, 2)
                QTest.keyClick(row, Qt.Key.Key_Return)
                self.assertEqual(review.call_count, 3)
            page.close()

    def test_missing_reps_displays_warning_and_does_not_navigate(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as directory:
            state = AppState(Path(directory))
            routine = Routine("one", "Example", Path(directory) / "video.mp4")
            state._routines[routine.routine_id] = routine
            page = DoctorPage(state, lambda _: None)
            page.show()
            app.processEvents()
            row = page.items.itemWidget(page.items.item(0))
            warning = next(label for label in row.findChildren(QLabel) if label.text() == "Data Wrong")
            self.assertIn("No repetition videos", warning.toolTip())
            with patch.object(page, "view_reps") as view:
                QTest.mouseMove(row, QPoint(5, 5))
                QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
                self.assertFalse(row.review_hint.isVisible())
                view.assert_not_called()
            page.close()
