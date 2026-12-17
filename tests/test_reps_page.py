import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt6.QtWidgets import QApplication, QLabel, QPushButton
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest

from models.app_state import AppState
from ui.main_window import MainWindow
from ui.routes import Page


class RepsPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_name_and_rep_videos(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            window = MainWindow(state)
            reps = Path(folder) / "reps" / "a"
            reps.mkdir(parents=True)
            for number in (1, 2, 3):
                (reps / f"rep{number}.mp4").write_bytes(bytes([number]) * 10)
            state.registration.name = "Squat"
            video = state.new_clip_path()
            shutil.copyfile(reps / "rep2.mp4", video)
            state.publish(video)

            doctor = window.pages[Page.DOCTOR]
            row = doctor.items.itemWidget(doctor.items.item(0))
            self.assertIn("Squat (recommended reps: 3)", [w.text() for w in row.findChildren(QLabel)])
            window.show()
            window.navigate(Page.DOCTOR)
            QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
            page = window.pages[Page.REPS]
            self.assertIs(window.stack.currentWidget(), page)
            self.assertEqual(page.items.count(), 3)
            self.assertEqual(page.items.currentRow(), 1)
            next(b for b in page.findChildren(QPushButton) if b.text() == "Back").click()
            self.assertIs(window.stack.currentWidget(), doctor)
            window.close()
