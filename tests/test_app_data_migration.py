import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from models.app_state import AppState


class AppDataMigrationTests(unittest.TestCase):
    def test_previous_application_name_data_is_copied(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            old = root / "Workshop group1 demo app"
            data = old / "data"
            data.mkdir(parents=True)
            (data / "routine-abc.json").write_text(json.dumps({"name": "Old routine"}))
            (data / "routine-abc.mp4").write_bytes(b"video")
            destination = root / "Tracepose" / "data"
            state = AppState(destination)
            state._migrate_legacy_data(root / "repository", root / "legacy", old)
            self.assertEqual(AppState(destination).routines[0].name, "Old routine")
            self.assertTrue((data / "routine-abc.mp4").exists())

    def test_default_directory_uses_local_app_data(self):
        with TemporaryDirectory() as folder:
            paths = SimpleNamespace(
                StandardLocation=SimpleNamespace(AppLocalDataLocation=1),
                writableLocation=lambda _: folder,
            )
            with patch("models.app_state.QStandardPaths", paths), \
                    patch.object(AppState, "_migrate_legacy_data"):
                state = AppState()
            self.assertEqual(state.directory, Path(folder) / "data")

    def test_migrates_routines_reps_reports_and_history_only_once(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "old"
            dataset = root / "dataset"
            dataset.mkdir(parents=True)
            (dataset / "routine-abc.json").write_text(json.dumps({"name": "Example", "template": True}))
            (dataset / "routine-abc.mp4").write_bytes(b"video")
            (dataset / "routine-abc.template").write_bytes(b"template")
            reps = dataset / "reps" / "abc"
            reps.mkdir(parents=True)
            (reps / "rep1.mp4").write_bytes(b"rep")
            (dataset / "csv").mkdir()
            (dataset / "csv" / "report.csv").write_text("report")
            with closing(sqlite3.connect(dataset / "scores.sqlite3")) as db:
                db.execute("CREATE TABLE scores (value INTEGER)")
                db.execute("INSERT INTO scores VALUES (42)")
                db.commit()
            dest = Path(folder) / "appdata" / "data"
            state = AppState(dest)
            state._migrate_legacy_data(root, Path(folder) / "legacy")
            self.assertEqual((dest / "reps" / "abc" / "rep1.mp4").read_bytes(), b"rep")
            self.assertTrue((dest / "csv" / "report.csv").exists())
            with closing(sqlite3.connect(dest / "scores.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT value FROM scores").fetchone(), (42,))
            self.assertEqual(AppState(dest).routines[0].name, "Example")
            (dest / "routine-abc.json").unlink()
            state._migrate_legacy_data(root, Path(folder) / "legacy")
            self.assertFalse((dest / "routine-abc.json").exists())
            self.assertTrue((dataset / "routine-abc.json").exists())
