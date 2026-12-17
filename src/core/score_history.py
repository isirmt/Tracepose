"""One average per scored session for each registered demo."""

import sqlite3
from statistics import mean
from contextlib import closing


class ScoreHistory:
    def __init__(self, directory, routine_id):
        self.path = directory / "scores.sqlite3"
        self.routine_id = routine_id
        self.scores = []
        self.best = None
        self.available = True
        try:
            directory.mkdir(parents=True, exist_ok=True)
            with closing(self.connect()) as db:
                # Legacy averages cannot be rescored without individual distances.
                db.execute("""CREATE TABLE IF NOT EXISTS session_scores_quadratic_v1 (
                    id INTEGER PRIMARY KEY, routine TEXT NOT NULL,
                    recorded_at TEXT DEFAULT CURRENT_TIMESTAMP, points REAL NOT NULL
                )""")
                self.scores = [row[0] for row in db.execute(
                    "SELECT points FROM session_scores_quadratic_v1 WHERE routine = ? ORDER BY id", (routine_id,)
                )]
            self.best = max(self.scores, default=None)
        except (OSError, sqlite3.Error):
            self.available = False
        self.start = len(self.scores)
        self.previous_best = self.best
        self.average = None

    def connect(self):
        return sqlite3.connect(self.path, timeout=0.2, isolation_level=None)

    def record_session(self, scores):
        valid = [s for s in scores if s is not None]
        if not valid:
            return
        score = self.average = mean(valid)
        if self.available:
            try:
                with closing(self.connect()) as db:
                    db.execute("INSERT INTO session_scores_quadratic_v1 (routine, points) VALUES (?, ?)",
                               (self.routine_id, score))
            except sqlite3.Error:
                self.available = False
        self.scores.append(score)
        if score is not None and (self.best is None or score > self.best):
            self.best = score
