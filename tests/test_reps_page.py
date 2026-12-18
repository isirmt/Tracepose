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
from video_fixture import make_video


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
            self.assertIn("Squat", [w.text() for w in row.findChildren(QLabel)])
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

    def test_timeline_seeks_selected_rep(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = make_video(root)
            state = AppState(root)
            state.registration.name = "Exercise"
            video = state.new_clip_path()
            shutil.copyfile(source, video)
            state.publish(video)
            routine = state.routines[0]
            reps = root / "reps" / routine.routine_id
            reps.mkdir(parents=True)
            shutil.copyfile(source, reps / "rep1.mp4")
            window = MainWindow(state)
            window.show()
            state.viewing = routine
            window.navigate(Page.REPS)
            page = window.pages[Page.REPS]
            for _ in range(200):
                if page.timeline.maximum() > 0 and page.timeline.frames:
                    break
                QTest.qWait(20)
            self.assertTrue(page.timeline.frames)
            self.assertGreater(page.timeline.maximum(), 0)
            page.player.pause()
            QTest.mouseClick(page.timeline, Qt.MouseButton.LeftButton,
                             pos=QPoint(page.timeline.width() // 2, page.timeline.height() // 2))
            self.assertAlmostEqual(page.player.position(), page.timeline.maximum() // 2, delta=150)
            window.close()
