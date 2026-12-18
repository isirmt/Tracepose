"""One average per scored session for each registered demo."""

import sqlite3
from datetime import datetime, timezone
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
                db.execute("""CREATE TABLE IF NOT EXISTS practice_sessions (
                    id INTEGER PRIMARY KEY, routine TEXT NOT NULL,
                    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    target_reps INTEGER NOT NULL, threshold REAL NOT NULL,
                    score_version TEXT NOT NULL, average_score REAL,
                    history_id INTEGER REFERENCES session_scores_quadratic_v1(id)
                )""")
                db.execute("""CREATE TABLE IF NOT EXISTS practice_repetitions (
                    session_id INTEGER NOT NULL REFERENCES practice_sessions(id) ON DELETE CASCADE,
                    rep_number INTEGER NOT NULL, distance REAL, reason TEXT NOT NULL,
                    score REAL, PRIMARY KEY (session_id, rep_number)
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
        self.session_recorded_at = None

    def connect(self):
        db = sqlite3.connect(self.path, timeout=0.2, isolation_level=None)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def record_session(self, scores, *, assessments=None, target_reps=None, threshold=None):
        scores = list(scores)
        if assessments is not None:
            assessments = list(assessments)
            if len(assessments) != len(scores) or target_reps is None or threshold is None:
                raise ValueError("Practice results, target and threshold must match the scores")
        valid = [s for s in scores if s is not None]
        if not valid and assessments is None:
            return
        score = self.average = mean(valid) if valid else None
        if assessments is not None:
            self.session_recorded_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        if self.available:
            try:
                with closing(self.connect()) as db:
                    db.execute("BEGIN")
                    try:
                        history_id = None
                        if score is not None:
                            history_id = db.execute(
                                "INSERT INTO session_scores_quadratic_v1 (routine, points) VALUES (?, ?)",
                                (self.routine_id, score),
                            ).lastrowid
                        if assessments is not None:
                            session_id = db.execute(
                                """INSERT INTO practice_sessions
                                (routine, recorded_at, target_reps, threshold, score_version, average_score, history_id)
                                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                                (self.routine_id, self.session_recorded_at, target_reps, threshold, "quadratic_v1", score, history_id),
                            ).lastrowid
                            db.executemany(
                                """INSERT INTO practice_repetitions
                                (session_id, rep_number, distance, reason, score) VALUES (?, ?, ?, ?, ?)""",
                                [(session_id, number, result.distance, result.reason, points)
                                 for number, (result, points) in enumerate(zip(assessments, scores), 1)],
                            )
                        db.execute("COMMIT")
                    except Exception:
                        db.execute("ROLLBACK")
                        raise
            except sqlite3.Error:
                self.available = False
        if score is not None:
            self.scores.append(score)
        if score is not None and (self.best is None or score > self.best):
            self.best = score
