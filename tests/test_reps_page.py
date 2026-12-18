import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
            self.assertTrue(page.timeline.isVisible())
            self.assertGreaterEqual(page.timeline.height(), 44)
            self.assertGreater(page.timeline.maximum(), 0)
            QTest.mousePress(page.timeline, Qt.MouseButton.LeftButton,
                             pos=QPoint(page.timeline.width() // 3, page.timeline.height() // 2))
            self.assertFalse(page.player.isPlaying())
            QTest.qWait(120)
            held_position = page.player.position()
            QTest.qWait(120)
            self.assertEqual(page.player.position(), held_position)
            QTest.mouseRelease(page.timeline, Qt.MouseButton.LeftButton,
                               pos=QPoint(page.timeline.width() // 3, page.timeline.height() // 2))
            self.assertTrue(page.player.isPlaying())
            page.player.pause()
            QTest.mouseClick(page.timeline, Qt.MouseButton.LeftButton,
                             pos=QPoint(page.timeline.width() // 2, page.timeline.height() // 2))
            self.assertAlmostEqual(page.player.position(), page.timeline.maximum() // 2, delta=150)
            self.assertFalse(page.player.isPlaying())
            window.close()

    def test_list_font_and_empty_compact_timeline_are_visible(self):
        with TemporaryDirectory() as folder:
            window = MainWindow(AppState(Path(folder)))
            stylesheet = Path(__file__).resolve().parents[1] / "src" / "ui" / "styles.qss"
            window.setStyleSheet(stylesheet.read_text(encoding="utf-8"))
            window.show()
            window.navigate(Page.REPS)
            page = window.pages[Page.REPS]
            self.app.processEvents()
            self.assertEqual(page.items.font().pixelSize(), 16)
            self.assertTrue(page.timeline.isVisible())
            image = page.timeline.grab().toImage()
            color = image.pixelColor(page.timeline.width() // 2, page.timeline.height() // 2)
            self.assertEqual(color.name(), "#a7bbc2")
            window.close()

    def test_drag_coalesces_seeks_and_applies_release_position(self):
        with TemporaryDirectory() as folder:
            window = MainWindow(AppState(Path(folder)))
            page = window.pages[Page.REPS]
            timeline = page.timeline
            timeline.resize(420, 44)
            timeline.setMaximum(10000)
            with patch.object(page.player, "setPosition") as seek:
                QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=QPoint(110, 20))
                # The coalescing logic does not depend on the platform's mouse
                # delivery to a hidden widget. Mouse dragging is tested on a
                # visible timeline in test_clip_timeline.
                timeline.setValue(5000)
                timeline.setValue(7500)
                self.assertEqual(seek.call_count, 1)
                for _ in range(100):
                    if seek.call_args.args[0] == 7500:
                        break
                    QTest.qWait(10)
                self.assertEqual(seek.call_args.args[0], 7500)
                timeline.setValue(8500)
                QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(350, 20))
                self.assertEqual(seek.call_args.args[0], 8500)
                self.assertFalse(page.seek_timer.isActive())
            window.close()
