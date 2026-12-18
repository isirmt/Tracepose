import unittest

from PyQt6.QtWidgets import QApplication

from views.practice_review import PracticeReview


class PracticeReviewSelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_segment_buttons_and_dropdown_selection(self):
        page = PracticeReview()
        page.clips = {i: [] for i in range(1, 12)}
        page._set_reps(list(range(1, 11)), 3)
        self.assertIs(page.selection.currentWidget(), page.segments)
        self.assertTrue(page.segment_group.button(3).isChecked())
        self.assertEqual(page.segment_group.button(1).property("segment"), "first")
        self.assertEqual(page.segment_group.button(10).property("segment"), "last")
        page.segment_group.button(5).click()
        self.assertEqual(page.selector.currentData(), 5)
        page.selector.setCurrentIndex(page.selector.findData(7))
        self.assertTrue(page.segment_group.button(7).isChecked())
        page._set_reps(list(range(1, 12)), 11)
        self.assertIs(page.selection.currentWidget(), page.selector)
        self.assertEqual(page.selector.currentData(), 11)
        page._set_reps([2], 2)
        self.assertEqual(page.segment_group.button(2).property("segment"), "only")
        self.assertEqual(page.demo_badge.text(), "Demo")
        self.assertIs(page.demo_badge.parentWidget(), page.demo.video)
        page.clear()
        page.close()
