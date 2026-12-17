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
    def test_row_opens_review_and_delete_remains_separate(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as directory:
            state = AppState(Path(directory))
            routine = Routine("one", "Example", Path(directory) / "video.mp4")
            state._routines[routine.routine_id] = routine
            page = DoctorPage(state, lambda _: None)
            page.resize(800, 600)
            page.show()
            app.processEvents()
            row = page.items.itemWidget(page.items.item(0))
            delete = row.findChild(Button, "removeRoutineButton")
            warning = next(label for label in row.findChildren(QLabel) if label.text() == "Missing data")
            self.assertIn("both feet", warning.toolTip())
            self.assertEqual(row.toolTip(), warning.toolTip())
            self.assertEqual(delete.toolTip(), warning.toolTip())
            with patch.object(page, "review") as review, patch.object(page, "remove") as remove:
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
