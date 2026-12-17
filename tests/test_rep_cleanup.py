import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from models.app_state import AppState
from views.reps_page import rep_clips


class RepCleanup(unittest.TestCase):
    def test_old_folder_is_adopted_then_deleted_with_the_routine(self):
        with TemporaryDirectory() as folder:
            state = AppState(Path(folder))
            old = Path(folder) / "reps" / "random"
            old.mkdir(parents=True)
            (old / "rep1.mp4").write_bytes(b"video")
            state.registration.name = "Squat"
            video = state.new_clip_path()
            video.write_bytes(b"video")
            state.publish(video)
            routine = state.routines[0]

            self.assertEqual(len(rep_clips(routine, state.directory)), 1)
            owned = Path(folder) / "reps" / routine.routine_id
            self.assertTrue(owned.is_dir())
            self.assertFalse(old.exists())
            state.delete_routine(routine.routine_id)
            self.assertFalse(owned.exists())
