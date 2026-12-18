import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from core.practice import Assessment
from core.score_history import ScoreHistory


class ScoreHistoryTests(unittest.TestCase):
    def test_saves_session_and_reps_with_existing_history(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with closing(sqlite3.connect(root / "scores.sqlite3")) as db:
                db.execute("CREATE TABLE session_scores_quadratic_v1 (id INTEGER PRIMARY KEY, routine TEXT NOT NULL, recorded_at TEXT DEFAULT CURRENT_TIMESTAMP, points REAL NOT NULL)")
                db.execute("INSERT INTO session_scores_quadratic_v1 (routine, points) VALUES ('demo', 75)")
                db.commit()
            history = ScoreHistory(root, "demo")
            results = [Assessment(.1), Assessment(.4), Assessment(None, "tracking gap")]
            scores = [result.score(.3) for result in results]
            history.record_session(scores, assessments=results, target_reps=5, threshold=.3)
            self.assertEqual(history.scores, [75, sum(scores[:2]) / 2])
            with closing(history.connect()) as db:
                session = db.execute("SELECT id, routine, recorded_at, target_reps, threshold, score_version, average_score, history_id FROM practice_sessions").fetchone()
                self.assertEqual(session[1], "demo")
                self.assertTrue(session[2].endswith("Z"))
                self.assertEqual(session[2], history.session_recorded_at)
                self.assertEqual(session[3:6], (5, .3, "quadratic_v1"))
                self.assertEqual(session[6], history.average)
                self.assertIsNotNone(session[7])
                rows = db.execute("SELECT rep_number, distance, reason, score FROM practice_repetitions WHERE session_id=? ORDER BY rep_number", (session[0],)).fetchall()
                self.assertEqual(rows, [(1, .1, "", scores[0]), (2, .4, "", scores[1]), (3, None, "tracking gap", None)])
            self.assertEqual(ScoreHistory(root, "demo").scores, history.scores)

    def test_unscored_session_is_saved_without_average(self):
        with TemporaryDirectory() as folder:
            history = ScoreHistory(Path(folder), "demo")
            history.record_session([None], assessments=[Assessment(None, "missing")], target_reps=3, threshold=.3)
            self.assertEqual(history.scores, [])
            with closing(history.connect()) as db:
                self.assertEqual(db.execute("SELECT average_score, history_id FROM practice_sessions").fetchone(), (None, None))
                self.assertEqual(db.execute("SELECT distance, reason, score FROM practice_repetitions").fetchone(), (None, "missing", None))

    def test_failed_rep_write_rolls_back_all_records(self):
        with TemporaryDirectory() as folder:
            history = ScoreHistory(Path(folder), "demo")
            with closing(history.connect()) as db:
                db.execute("CREATE TRIGGER fail_rep BEFORE INSERT ON practice_repetitions BEGIN SELECT RAISE(ABORT, 'test'); END")
            history.record_session([50], assessments=[Assessment(.2)], target_reps=1, threshold=.3)
            self.assertFalse(history.available)
            with closing(history.connect()) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM practice_sessions").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT count(*) FROM session_scores_quadratic_v1").fetchone()[0], 0)
