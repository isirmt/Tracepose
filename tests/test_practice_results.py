import unittest
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QPushButton
from PyQt6.QtTest import QTest

from core.practice import Assessment
from views.practice_results import PracticeResults
from ui.result_details import export_filename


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
        self.assertIn("could not be evaluated", page.review_empty.text())
        self.assertFalse(page.score.grab().isNull())
        page.close()

    def test_review_area_stays_same_height_when_all_reps_match(self):
        page = PracticeResults()
        routine = SimpleNamespace(dtw_threshold=0.3)
        history = SimpleNamespace(average=80, previous_best=None, scores=[80])
        page.resize(800, 650)
        page.display(routine, [Assessment(.5)], 1, history, {1: []})
        page.show()
        QTest.qWait(20)
        before = (page.review_area.height(), page.chart.geometry(), page.choose.geometry())
        page.display(routine, [Assessment(.1)], 1, history)
        QTest.qWait(20)
        self.assertEqual(page.review_empty.text(), "All reps matched!")
        self.assertEqual(page.review_empty.alignment(), Qt.AlignmentFlag.AlignCenter)
        self.assertEqual((page.review_area.height(), page.chart.geometry(), page.choose.geometry()), before)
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

    def test_export_current_session_csv_and_cancel(self):
        page = PracticeResults()
        routine = SimpleNamespace(routine_id="demo", name="運動", dtw_threshold=0.3)
        history = SimpleNamespace(average=50, previous_best=None, scores=[50],
                                  session_recorded_at="2026-12-18T10:30:00.000Z")
        page.display(routine, [Assessment(.12345678), Assessment(None, "=missing")], 3, history)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "result.csv"
            with patch("ui.result_details.QFileDialog.getSaveFileName", return_value=(str(path), "CSV")) as dialog:
                page.details.export.click()
            local = datetime.fromisoformat(history.session_recorded_at.replace("Z", "+00:00")).astimezone()
            self.assertEqual(Path(dialog.call_args.args[2]).name, f"practice_運動_{local:%Y-%m-%d_%H-%M-%S}.csv")
            with path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["routine_name"], "運動")
            self.assertEqual(rows[0]["recorded_at_utc"], history.session_recorded_at)
            self.assertEqual(rows[0]["dtw_distance"], "0.12345678")
            self.assertEqual(rows[0]["target_reps"], "3")
            self.assertEqual(rows[1]["result"], "Not evaluated")
            self.assertEqual(rows[1]["dtw_distance"], "")
            self.assertEqual(rows[1]["reason"], "'=missing")
            with patch("ui.result_details.QFileDialog.getSaveFileName", return_value=("", "")):
                page.details.export.click()
            self.assertTrue(path.exists())
            with patch("ui.result_details.QFileDialog.getSaveFileName", return_value=(str(path), "CSV")), \
                    patch("ui.result_details.export_practice_csv", side_effect=OSError("disk full")), \
                    patch("ui.result_details.QMessageBox.warning") as warning:
                page.details.export.click()
            warning.assert_called_once()
        page.close()

    def test_export_filename_handles_unsafe_names(self):
        filename = export_filename(' 運動:テスト? ', '2026-12-18T10:30:00Z')
        self.assertTrue(filename.startswith('practice_運動_テスト_'))
        self.assertTrue(filename.endswith('.csv'))
        self.assertNotIn('/', filename)
        self.assertNotIn(':', filename)
