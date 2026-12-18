import unittest
from types import SimpleNamespace

from PyQt6.QtCore import Qt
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

    def test_detail_sheet_shows_results_and_closes(self):
        page = PracticeResults()
        page.resize(800, 600)
        routine = SimpleNamespace(dtw_threshold=0.3)
        history = SimpleNamespace(average=50, previous_best=None, scores=[50])
        page.display(routine, [Assessment(.1), Assessment(.4), Assessment(None, "Missing joints")], 3, history)
        page.show()
        page.detail.click()
        self.assertTrue(page.details.isVisible())
        self.assertEqual(page.details.table.rowCount(), 3)
        self.assertEqual(page.details.table.item(1, 1).text(), "0.4000")
        self.assertEqual(page.details.table.item(1, 2).text(), "Above limit")
        self.assertEqual(page.details.table.item(2, 2).text(), "Not evaluated")
        self.assertEqual(page.details.table.item(2, 4).text(), "Missing joints")
        page.details.close_button.click()
        self.assertFalse(page.details.isVisible())
        page.detail.click()
        QTest.keyClick(page.details.close_button, Qt.Key.Key_Escape)
        self.assertFalse(page.details.isVisible())
        page.close()
