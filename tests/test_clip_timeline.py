import unittest

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.clip_timeline import ClipTimeline, SeekTimeline


class ClipTimelineTests(unittest.TestCase):
    def test_drag_handles_and_seek(self):
        app = QApplication.instance() or QApplication([])
        timeline = ClipTimeline()
        timeline.resize(420, 88)
        timeline.set_duration(10000)
        timeline.set_range(0, 10000)
        timeline.rangeChanged.connect(timeline.set_range)
        positions = []
        timeline.seekRequested.connect(positions.append)
        timeline.show()
        app.processEvents()
        QTest.mouseMove(timeline, QPoint(10, 40))
        self.assertEqual(timeline.cursor().shape(), Qt.CursorShape.SizeHorCursor)
        QTest.mouseMove(timeline, QPoint(210, 40))
        self.assertEqual(timeline.cursor().shape(), Qt.CursorShape.ArrowCursor)
        QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=QPoint(10, 40))
        QTest.mouseMove(timeline, QPoint(110, 40))
        QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(110, 40))
        self.assertEqual((timeline.start, timeline.end), (2500, 10000))
        QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=QPoint(410, 40))
        QTest.mouseMove(timeline, QPoint(310, 40))
        QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(310, 40))
        self.assertEqual((timeline.start, timeline.end), (2500, 7500))
        QTest.mouseClick(timeline, Qt.MouseButton.LeftButton, pos=QPoint(210, 40))
        self.assertEqual(positions, [5000])
        QTest.keyClick(timeline, Qt.Key.Key_Right)
        self.assertEqual(timeline.start, 2600)
        timeline.close()

    def test_playback_timeline_click_drag_and_keyboard(self):
        app = QApplication.instance() or QApplication([])
        timeline = SeekTimeline()
        timeline.resize(420, 88)
        timeline.setMaximum(10000)
        positions = []
        timeline.valueChanged.connect(positions.append)
        timeline.show()
        app.processEvents()
        QTest.mouseClick(timeline, Qt.MouseButton.LeftButton, pos=QPoint(210, 40))
        self.assertEqual(timeline.value(), 5000)
        QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=QPoint(110, 40))
        QTest.mouseMove(timeline, QPoint(310, 40))
        QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=QPoint(310, 40))
        self.assertEqual(timeline.value(), 7500)
        QTest.keyClick(timeline, Qt.Key.Key_Right)
        self.assertEqual(timeline.value(), 7600)
        self.assertEqual(positions, [5000, 2500, 7500, 7600])
        timeline.close()
