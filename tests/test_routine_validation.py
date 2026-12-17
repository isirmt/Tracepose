import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from core.motion_profile import PROFILE_VERSION
from core.routine_validation import routine_problem
from models.app_state import Routine


class RoutineValidationTests(unittest.TestCase):
    def test_missing_clips_template_corrupt_and_unusable_profile(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            template = root / "motion.template"
            routine = Routine("one", "Example", root / "video.mp4", template, exercise="auto")
            clip = root / "rep1.mp4"
            self.assertIn("No repetition", routine_problem(routine, []))
            self.assertIn("missing", routine_problem(routine, [clip]))
            template.write_bytes(b"invalid")
            self.assertIn("cannot be read", routine_problem(routine, [clip]))
            profile = {"version": PROFILE_VERSION, "status": "unavailable", "reason": "No clear movement"}
            with patch("core.routine_validation.PoseSequence.load", return_value=SimpleNamespace(metadata={"motion_profile": profile})):
                self.assertIn("No clear movement", routine_problem(routine, [clip]))
                profile["status"] = "ok"
                self.assertIsNone(routine_problem(routine, [clip]))
