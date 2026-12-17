import unittest

from PyQt6.QtWidgets import QApplication

from core.practice import Assessment
from ui.repetition_progress import RepetitionProgress


class RepetitionProgressTests(unittest.TestCase):
    def test_repetitions_render_each_assessment_state(self):
        app = QApplication.instance() or QApplication([])
        progress = RepetitionProgress()
        progress.resize(240, 240)
        progress.setRange(0, 5)
        progress.setValue(4)
        progress.set_assessments({1: Assessment(0.2), 2: Assessment(0.7), 3: Assessment(None)}, 0.4)
        progress.show()
        app.processEvents()
        image = progress.grab().toImage()
        colors = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
        self.assertTrue({"#16866a", "#b45309", "#8997a0", "#73a9c1", "#e2e8eb"} <= colors)
        self.assertEqual(progress.text(), "4 / 5")
        progress.close()
