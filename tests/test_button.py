import unittest

from PyQt6.QtCore import QEvent, QPointF, QSize, Qt
from PyQt6.QtGui import QColor, QEnterEvent, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QPushButton

from ui.button import Button, LinkButton


class ButtonIconTests(unittest.TestCase):
    def test_link_underline_toggles_on_hover(self):
        app = QApplication.instance() or QApplication([])
        button = LinkButton("Export (.zip)")
        button.setObjectName("presetExportLink")
        button.setStyleSheet("QPushButton { font-size: 14px; } QPushButton#presetExportLink { color: #333; }")
        self.assertTrue(button.font().underline())
        point = QPointF(1, 1)
        button.enterEvent(QEnterEvent(point, point, point))
        self.assertFalse(button.font().underline())
        button.leaveEvent(QEvent(QEvent.Type.Leave))
        self.assertTrue(button.font().underline())

    def test_gap_increases_and_vertical_placement_matches_qt(self):
        app = QApplication.instance() or QApplication([])
        for direction in (Qt.LayoutDirection.LeftToRight, Qt.LayoutDirection.RightToLeft):
            with self.subTest(direction=direction):
                pixmap = QPixmap(18, 18)
                pixmap.fill(QColor("red"))
                def measure(button):
                    button.setStyleSheet("QPushButton { background: white; color: black; border: none; font-size: 20px; }")
                    button.setIcon(QIcon(pixmap))
                    button.setIconSize(QSize(18, 18))
                    button.setLayoutDirection(direction)
                    button.resize(200, 50)
                    button.show()
                    app.processEvents()
                    image = button.grab().toImage()
                    red, black = [], []
                    for y in range(image.height()):
                        for x in range(image.width()):
                            pixel = image.pixelColor(x, y)
                            if pixel.red() > 240 and pixel.green() < 10 and pixel.blue() < 10:
                                red.append((x, y))
                            elif max(pixel.red(), pixel.green(), pixel.blue()) < 80:
                                black.append((x, y))
                    self.assertTrue(red and black)
                    icon_x = [x for x, _ in red]
                    text_x = [x for x, _ in black]
                    gap = (min(text_x) - max(icon_x) - 1 if direction == Qt.LayoutDirection.LeftToRight
                           else min(icon_x) - max(text_x) - 1)
                    vertical = (min(y for _, y in red), max(y for _, y in red),
                                min(y for _, y in black), max(y for _, y in black))
                    button.close()
                    return gap, vertical

                original_gap, original_vertical = measure(QPushButton("Test"))
                new_gap, new_vertical = measure(Button("Test", rounded=False))
                self.assertEqual(new_vertical, original_vertical)
                self.assertGreaterEqual(new_gap, original_gap + 3)
