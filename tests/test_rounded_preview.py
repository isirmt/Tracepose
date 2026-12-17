import unittest

from PyQt6.QtGui import QColor, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget
from pathlib import Path

from ui.rounded_preview import RoundedPreview
from ui.video_preview import VideoPreview


class RoundedPreviewTests(unittest.TestCase):
    def test_background_and_video_are_clipped_to_rounded_corners(self):
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.setStyleSheet("background: white;")
        parent.resize(140, 100)
        preview = RoundedPreview(parent)
        preview.setGeometry(20, 10, 100, 80)
        parent.show()
        app.processEvents()
        image = parent.grab().toImage()
        self.assertEqual(image.pixelColor(20, 10).name(), "#ffffff")
        self.assertEqual(image.pixelColor(70, 50).name(), "#000000")
        frame = QPixmap(100, 80)
        frame.fill(QColor("red"))
        preview.setPixmap(frame)
        app.processEvents()
        image = parent.grab().toImage()
        self.assertEqual(image.pixelColor(20, 10).name(), "#ffffff")
        self.assertEqual(image.pixelColor(70, 50).name(), "#ff0000")
        parent.close()

    def test_editing_preview_and_time_labels_stay_inside_rounded_corners(self):
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.setStyleSheet("background: white;\n" +
                             (Path(__file__).resolve().parents[1] / "src/ui/styles.qss").read_text())
        parent.resize(240, 160)
        preview = VideoPreview(parent)
        preview.setGeometry(20, 10, 200, 130)
        preview.set_times(1000, 2000)
        parent.show()
        app.processEvents()
        image = parent.grab().toImage()
        self.assertEqual(image.pixelColor(20, 10).name(), "#ffffff")
        self.assertEqual(image.pixelColor(219, 10).name(), "#ffffff")
        self.assertEqual(image.pixelColor(20, 139).name(), "#ffffff")
        self.assertEqual(image.pixelColor(219, 139).name(), "#ffffff")
        self.assertEqual(preview.start_time.geometry().left(), 0)
        self.assertEqual(preview.end_time.geometry().right(), preview.width() - 1)
        parent.close()
