import unittest

from PyQt6.QtWidgets import QApplication

from ui.score_badge import ScoreBadge


class ScoreBadgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_score_colors_and_rounding_at_thresholds(self):
        badge = ScoreBadge()
        for score, color, text in ((29.5, "#dc5062", "30"), (30, "#d99016", "30"),
                                   (69.9, "#d99016", "70"), (70, "#1f8070", "70")):
            badge.set_score(score)
            self.assertEqual(badge.score_color().name(), color)
            self.assertEqual(badge.text(), text)
            self.assertFalse(badge.grab().isNull())
