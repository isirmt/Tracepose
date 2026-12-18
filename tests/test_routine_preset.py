import json
import shutil
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtCore import QThreadPool, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QDialogButtonBox

from core.pose_sequence import SequenceBuilder, PoseSequence
from core.routine_preset import export_presets, import_presets
from models.app_state import AppState
from ui.routes import Page
from video_fixture import make_video
from views.doctor_page import DoctorPage, PresetSelectionDialog


def template_bytes():
    points = [SimpleNamespace(x=.5, y=.5, presence=1., visibility=1.) for _ in range(33)]
    world = [SimpleNamespace(x=0., y=0., z=0.) for _ in range(33)]
    world[23].x, world[24].x = -.2, .2
    world[11].y = world[12].y = -1.
    builder = SequenceBuilder()
    for ms in (0, 500, 1000):
        builder.append(ms, SimpleNamespace(pose_landmarks=[points], pose_world_landmarks=[world]))
    return builder.finish().to_bytes()


class RoutinePresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_routine(self, state, video, name, *, template=True):
        state.registration.name = name
        state.registration.target_reps = 7
        state.registration.dtw_threshold = .42
        state.registration.live_counts = (15, 12, 10, 8)
        target = state.new_clip_path()
        shutil.copyfile(video, target)
        state.publish(target, template_bytes() if template else None)
        routine = state.routines[-1]
        clips = state.directory / "reps" / routine.routine_id
        clips.mkdir(parents=True)
        shutil.copyfile(video, clips / "rep1.mp4")
        if template:
            (clips / "rep1.template").write_bytes(template_bytes())
        return routine

    def test_round_trip_preserves_routines_without_history_or_draft_changes(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            video = make_video(root)
            source = AppState(root / "source")
            first = self.make_routine(source, video, "運動 A")
            second = self.make_routine(source, video, "運動 B", template=False)
            archive = root / "presets.zip"
            export_presets(archive, [first, second])
            with zipfile.ZipFile(archive) as bundle:
                self.assertFalse(any("sqlite" in name or "csv" in name for name in bundle.namelist()))
            target = AppState(root / "target")
            target.registration.name = "Unfinished draft"
            changes = []
            target.routines_changed.connect(lambda: changes.append(True))
            self.assertEqual(import_presets(archive, target), 2)
            self.assertEqual(target.registration.name, "Unfinished draft")
            self.assertEqual(len(changes), 1)
            imported = target.routines
            self.assertEqual([r.name for r in imported], ["運動 A", "運動 B"])
            self.assertNotEqual(imported[0].routine_id, first.routine_id)
            self.assertEqual((imported[0].target_reps, imported[0].dtw_threshold, imported[0].live_counts), (7, .42, (15, 12, 10, 8)))
            self.assertEqual(imported[0].video_path.read_bytes(), first.video_path.read_bytes())
            self.assertEqual(PoseSequence.load(imported[0].motion_template).pose.shape, (3, 12, 3))
            rep = target.directory / "reps" / imported[0].routine_id / "rep1.mp4"
            self.assertEqual(rep.read_bytes(), imported[0].video_path.read_bytes())
            self.assertTrue(rep.with_suffix(".template").is_file())
            self.assertIsNone(imported[1].motion_template)
            self.assertEqual(len(AppState(target.directory).routines), 2)

    def test_bad_archive_does_not_import_or_write_outside_target(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "bad.zip"
            manifest = {"format": "routine-preset", "version": 1,
                        "routines": [{"name": "Test", "exercise": "auto", "target_reps": 10,
                                      "dtw_threshold": .3, "template": False, "reps": []}]}
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("manifest.json", json.dumps(manifest))
                bundle.writestr("routines/0/video.mp4", b"video")
                bundle.writestr("../escape.txt", b"bad")
            state = AppState(root / "target")
            with self.assertRaises(ValueError):
                import_presets(archive, state)
            self.assertFalse(state.routines)
            self.assertFalse((root / "escape.txt").exists())
            self.assertEqual(list(state.directory.iterdir()), [])

    def test_failed_export_does_not_overwrite_existing_file(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            video = make_video(root)
            state = AppState(root / "source")
            routine = self.make_routine(state, video, "Example")
            destination = root / "existing.zip"
            destination.write_bytes(b"original")
            routine.motion_template.unlink()
            with self.assertRaises(ValueError):
                export_presets(destination, [routine])
            self.assertEqual(destination.read_bytes(), b"original")

    def test_failed_import_rolls_back_moved_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            video = make_video(root)
            source = AppState(root / "source")
            routine = self.make_routine(source, video, "Example")
            archive = root / "preset.zip"
            export_presets(archive, [routine])
            target = AppState(root / "target")
            original = Path.replace
            calls = []

            def fail_second_move(path, destination):
                calls.append(path)
                if len(calls) == 2:
                    raise OSError("disk full")
                return original(path, destination)

            with patch("core.routine_preset.Path.replace", fail_second_move):
                with self.assertRaises(OSError):
                    import_presets(archive, target)
            self.assertFalse(target.routines)
            self.assertEqual(list(target.directory.glob("routine-*")), [])

    def test_doctor_buttons_export_and_import(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            video = make_video(root)
            source = AppState(root / "source")
            routine = self.make_routine(source, video, "Exercise")
            self.make_routine(source, video, "Incomplete", template=False)
            page = DoctorPage(source, lambda _: None)
            self.assertEqual(page.items.count(), 2)
            self.assertFalse(page.import_button.icon().isNull())
            self.assertEqual(page.export_button.text(), "Export (.zip)")
            self.assertTrue(page.export_button.icon().isNull())
            dialog = PresetSelectionDialog([routine])
            save = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save)
            self.assertEqual(save.objectName(), "primaryButton")
            self.assertEqual(dialog.items.objectName(), "presetRoutineList")
            dialog.setStyleSheet((Path(__file__).resolve().parents[1] / "src/ui/styles.qss").read_text(encoding="utf-8"))
            dialog.show()
            self.app.processEvents()
            cancel = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel)
            self.assertEqual(save.size(), cancel.size())
            self.assertEqual(save.font(), cancel.font())
            self.assertEqual(dialog.selected(), [routine])
            dialog.items.item(0).setCheckState(Qt.CheckState.Unchecked)
            self.assertEqual(dialog.selected(), [])
            destination = root / "chosen.zip"
            with patch("views.doctor_page.PresetSelectionDialog") as selection, \
                    patch("views.doctor_page.QFileDialog.getSaveFileName", return_value=(str(destination), "")), \
                    patch("views.doctor_page.QMessageBox.information"):
                selection.return_value.exec.return_value = QDialog.DialogCode.Accepted
                selection.return_value.selected.return_value = [routine]
                page.export_button.click()
                selection.assert_called_once_with([routine], page)
            self.assertTrue(destination.is_file())
            target = AppState(root / "target")
            imported_page = DoctorPage(target, lambda _: None)
            with patch("views.doctor_page.QFileDialog.getOpenFileName", return_value=(str(destination), "")), \
                    patch("views.doctor_page.QMessageBox.information"):
                imported_page.import_button.click()
            self.assertEqual([r.name for r in target.routines], ["Exercise"])
            self.assertEqual(imported_page.items.count(), 1)
            page.close()
            imported_page.close()
            QThreadPool.globalInstance().waitForDone()

    def test_export_is_disabled_when_every_routine_is_invalid(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = AppState(root / "source")
            self.make_routine(source, make_video(root), "Incomplete", template=False)
            page = DoctorPage(source, lambda _: None)
            self.assertEqual(page.items.count(), 1)
            self.assertFalse(page.export_button.isEnabled())
            page.close()
            QThreadPool.globalInstance().waitForDone()
