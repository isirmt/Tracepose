import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel

from models.app_state import AppState, Routine
from ui.button import Button
from views.doctor_page import DoctorPage


class DoctorRoutineRowTests(unittest.TestCase):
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
