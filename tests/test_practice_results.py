import unittest
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication, QPushButton
from PyQt6.QtTest import QTest

from core.practice import Assessment
from views.practice_results import PracticeResults


class PracticeResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_review_thumbnails_and_show_more(self):
        page = PracticeResults()
        routine = SimpleNamespace(dtw_threshold=0.3)
        history = SimpleNamespace(average=30, previous_best=None, scores=[30])
        results = [Assessment(0.5)] * 10
        page.resize(550, 650)
        page.display(routine, results, 10, history, {i: [] for i in range(1, 11)})
        page.show()
        QTest.qWait(50)
        self.assertEqual(page.score.results, results)
        buttons = page.review_section.findChildren(QPushButton)
        thumbnails = [b for b in buttons if b.objectName() == "reviewRepThumbnail"]
        visible = [b for b in thumbnails if b.isVisible()]
        self.assertGreater(len(visible), 2)
        self.assertLess(len(visible), len(thumbnails))
        self.assertTrue(page.more.isVisible())
        selected = []
        page.reviewRequested.connect(selected.append)
        visible[1].click()
        page.more.click()
        self.assertEqual(selected, [2, -1])
        page.resize(1100, 650)
        QTest.qWait(50)
        self.assertEqual(len([b for b in thumbnails if b.isVisible()]), 10)
        self.assertFalse(page.more.isVisible())
        page.resize(550, 650)
        QTest.qWait(50)
        self.assertLess(len([b for b in thumbnails if b.isVisible()]), 10)
        self.assertTrue(page.more.isVisible())
        page.close()

    def test_unscored_session_has_neutral_score_and_no_reviews(self):
        page = PracticeResults()
        routine = SimpleNamespace(dtw_threshold=0.3)
        history = SimpleNamespace(average=None, previous_best=None, scores=[])
        page.display(routine, [Assessment(None)], 1, history)
        self.assertEqual(page.score.text(), "—")
        self.assertTrue(page.review_section.isHidden())
        self.assertFalse(page.score.grab().isNull())
        page.close()
