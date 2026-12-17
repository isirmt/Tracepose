import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.rep_average import average_reps
from core.rep_report import save_report
from models.app_state import AppState
from test_rep_average import rep


class RepReport(unittest.TestCase):
    def test_unique_files(self):
        with TemporaryDirectory() as folder:
            reps = [rep(2000, .8), rep(4000, 1.0), rep(3000, 1.2)]
            files = []
            for number, sequence in enumerate(reps, 1):
                files.append(Path(folder) / f"rep{number}.template")
                files[-1].write_bytes(sequence.to_bytes())
            template = average_reps(reps)[0]
            first = save_report(Path(folder), "aaaaaaaa1", "Arm/Raise", template, files)
            second = save_report(Path(folder), "bbbbbbbb2", "Arm/Raise", template, files)
            self.assertNotEqual(first, second)
            self.assertTrue(first.name.startswith("Arm_Raise_"))
            with first.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.reader(file))
            self.assertEqual(rows[3], ["best_match", "rep2"])
            self.assertEqual([r[0] for r in rows[6:]], ["rep1", "rep2", "rep3", "all reps"])

    def test_deleting_a_routine_deletes_only_its_csv(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            state.registration.name = "Squat"
            video = state.new_clip_path()
            video.write_bytes(b"video")
            state.publish(video)
            routine_id = state.routines[0].routine_id
            reports = Path(folder) / "csv"
            reports.mkdir()
            mine = reports / f"Squat_date_{routine_id[:8]}.csv"
            other = reports / "Squat_date_otherid0.csv"
            mine.write_text("a")
            other.write_text("b")
            state.delete_routine(routine_id)
            self.assertFalse(mine.exists())
            self.assertTrue(other.exists())