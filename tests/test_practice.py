import json
import os
import shutil
import unittest
import numpy as np
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from core.pose_sequence import SequenceBuilder
from core.practice import Assessment, encouragement, summarize
from core.score_history import ScoreHistory
from models.app_state import AppState, Routine
from views.patient_page import PatientPage
from views.practice_review import ReviewClips
from video_fixture import make_video


def pose(y=0.5, knee=0.0, missing=False):
    points = [SimpleNamespace(x=0.5, y=y, visibility=1.0, presence=1.0) for _ in range(33)]
    world = [SimpleNamespace(x=0.0, y=0.0, z=0.0) for _ in range(33)]
    world[23].x, world[24].x = -0.2, 0.2
    world[11].y = world[12].y = -1.0
    world[25].x = knee
    if missing:
        points[25].visibility = 0
    return SimpleNamespace(pose_landmarks=[points], pose_world_landmarks=[world])


def reference():
    builder = SequenceBuilder()
    for ms in range(0, 1000, 50):
        builder.append(ms, pose())
    return builder.finish()


class PracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.video_dir = TemporaryDirectory()
        cls.addClassCleanup(cls.video_dir.cleanup)
        cls.video = make_video(cls.video_dir.name)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(QTest.qWait, 500)
        self.state = AppState(Path(directory.name))
        devices = patch("ui.camera_preview.QMediaDevices")
        devices.start().defaultVideoInput.return_value.isNull.return_value = True
        self.addCleanup(devices.stop)
        self.page = PatientPage(self.state, lambda _: None)
        self.page.show()
        self.addCleanup(self.page.close)
        self.now = 0

    def publish(self, target=3, exercise="squat", template=True):
        video = self.state.new_clip_path()
        shutil.copyfile(self.video, video)
        draft = self.state.registration
        draft.name = "Demo"
        draft.exercise = exercise
        draft.target_reps = target
        draft.dtw_threshold = 0.4
        self.state.publish(video, reference().to_bytes() if template else None)
        routine = self.state.routines[-1]
        clips = self.state.directory / "reps" / routine.routine_id
        clips.mkdir(parents=True)
        shutil.copyfile(video, clips / "rep1.mp4")
        self.state.routines_changed.emit()
        return routine

    def wait_for(self, condition):
        for _ in range(200):
            if condition():
                return
            QTest.qWait(10)
        self.fail(f"{self.page.phase} / {self.page.reference.text()}")

    def feed(self, heights, **kwargs):
        for y in heights:
            self.now += 50
            self.page.camera_preview.sample.emit(self.now, pose(y, **kwargs))

    def squat(self, **kwargs):
        self.feed([0.5] * 20 + [0.6] * 15 + [0.5] * 10, **kwargs)

    def test_selection_hides_routines_without_rep_clips(self):
        self.publish()
        invalid = Routine("missing", "Unavailable", self.state.directory / "missing.mp4")
        self.state._routines[invalid.routine_id] = invalid
        clips = self.state.directory / "reps" / invalid.routine_id
        clips.mkdir(parents=True)
        (clips / "rep1.mp4").write_bytes(b"video")
        self.state.routines_changed.emit()
        self.assertEqual(self.page.items.count(), 1)
        self.assertEqual(self.page.items.item(0).text(), "Demo")

    def test_selection_shows_history_chart_and_row_remains_clickable(self):
        routine = self.publish()
        item = self.page.items.item(0)
        self.assertTrue(self.page.items.itemWidget(item).chart.isHidden())
        self.assertTrue(self.page.items.itemWidget(item).score_badge.isHidden())
        history = ScoreHistory(self.state.directory, routine.routine_id)
        history.record_session([40])
        history.record_session([80])
        self.page.refresh()
        item = self.page.items.item(0)
        chart = self.page.items.itemWidget(item).chart
        self.assertFalse(chart.isHidden())
        self.assertEqual(chart.values, [40, 80])
        self.assertEqual(self.page.items.itemWidget(item).score_badge.score, 80)
        self.assertNotIn('<text ', chart.svg())
        self.assertIn('fill="url(#fill)"', chart.svg())
        rect = self.page.items.visualItemRect(item)
        QTest.mouseClick(self.page.items.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        self.assertIs(self.page.routine, routine)
        self.page.history.record_session([90])
        self.page.update_routine_chart(item, self.page.history.scores)
        self.assertEqual(chart.values, [40, 80, 90])
        self.assertEqual(self.page.items.itemWidget(item).score_badge.score, 90)

    def test_feet_warning_requires_sustained_missing_and_clears(self):
        self.publish()
        self.page.items.setCurrentRow(0)
        self.app.processEvents()
        camera_before = self.page.camera_preview.geometry()
        missing = pose()
        missing.pose_landmarks[0][27].visibility = 0.0
        self.page.on_sample(0, missing)
        for ms in (300, 600, 900, 1200, 1499):
            self.page.on_sample(ms, missing)
        self.assertTrue(self.page.feet_warning.isHidden())
        self.page.on_sample(1500, missing)
        self.assertFalse(self.page.feet_warning.isHidden())
        self.app.processEvents()
        self.assertEqual(self.page.camera_preview.geometry(), camera_before)
        self.assertEqual(self.page.feet_warning.animation.loopCount(), -1)
        self.page.on_sample(1550, pose())
        self.assertTrue(self.page.feet_warning.isHidden())
        self.assertIsNone(self.page.feet_warning.missing_since)

    def start(self):
        self.page.items.setCurrentRow(0)
        self.feed([0.5])
        self.wait_for(lambda: self.page.phase == "running")

    def test_score_spreads_typical_distances(self):
        for distance, expected in [(0, 100), (0.09, 100), (0.10, 99), (0.30, 29),
                                   (0.30001, 29), (0.31, 24), (0.40, 4),
                                   (0.60, 0), (None, None)]:
            with self.subTest(distance=distance):
                self.assertEqual(Assessment(distance).score(0.30), expected)
        scores = [Assessment(i / 100).score(0.30) for i in range(15, 26)]
        self.assertEqual(scores[::5], [89, 74, 54])
        self.assertTrue(all(a > b for a, b in zip(scores, scores[1:])))
        self.assertEqual(Assessment(0.40).score(0.60), 74)
        self.assertTrue(Assessment(0.30).matched(0.30))
        self.assertFalse(Assessment(0.30001).matched(0.30))

    def test_score_history_per_demo(self):
        directory = self.state.directory
        first = ScoreHistory(directory, "demo")
        with closing(first.connect()) as db:
            db.execute("CREATE TABLE session_scores_gaussian (id INTEGER PRIMARY KEY, routine TEXT, points REAL)")
            db.execute("INSERT INTO session_scores_gaussian (routine, points) VALUES ('demo', 99)")
        first.record_session([100, 60, None])
        again = ScoreHistory(directory, "demo")
        self.assertEqual(again.scores, [80])
        again.record_session([81, 82])
        self.assertEqual(again.scores, [80, 81.5])
        self.assertIn("New best", encouragement(again.average, again.previous_best))
        third = ScoreHistory(directory, "demo")
        third.record_session([100, 63])
        self.assertEqual(third.best, 81.5)
        self.assertIn("Matched your best", encouragement(third.average, third.previous_best))
        empty = ScoreHistory(directory, "demo")
        empty.record_session([None])
        self.assertEqual(empty.scores, [80, 81.5, 81.5])
        self.assertEqual(ScoreHistory(directory, "other").scores, [])

    def test_review_uses_elapsed_time_and_loops_after_longer_video(self):
        routine = self.publish()
        clips = ReviewClips()
        for number, duration in [(1, 2000), (2, 8500)]:
            for ms, intensity in [(0, 10), (1000, 80), (duration - 50, 150)]:
                clips.capture(5000 + ms, np.full((16, 16, 3), intensity, np.uint8), 15000)
            clips.complete(number, SimpleNamespace(start_ms=5000, end_ms=5000 + duration))
        review = self.page.review
        review.display(routine, clips.clips)
        self.wait_for(lambda: review.demo.player.duration() == 8000 and review.demo.player.position() > 0)
        timeline = review.slider
        timeline.resize(420, 88)
        point = QPoint(round(timeline._x(1000)), timeline.height() // 2)
        QTest.mousePress(timeline, Qt.MouseButton.LeftButton, pos=point)
        self.assertFalse(review.timer.isActive())
        self.assertFalse(review.demo.player.isPlaying())
        self.assertAlmostEqual(review.demo.player.position(), timeline.value(), delta=100)
        self.assertEqual(review.patient.image.pixelColor(0, 0).red(), 80)
        QTest.qWait(80)
        self.assertAlmostEqual(review.demo.player.position(), timeline.value(), delta=100)
        QTest.mouseRelease(timeline, Qt.MouseButton.LeftButton, pos=point)
        self.assertTrue(review.timer.isActive())
        review.play.click()
        self.assertEqual(review.slider.maximum(), 8000)
        for ms, intensity in [(999, 10), (1000, 80), (2000, 150), (7000, 150)]:
            review.slider.setValue(ms)
            self.assertEqual(review.patient.image.pixelColor(0, 0).red(), intensity)
        review.selector.setCurrentIndex(1)
        self.assertEqual(review.slider.maximum(), 8500)
        self.assertEqual(review.slider.value(), 0)
        review.slider.setValue(7700)
        review.play.click()
        self.wait_for(lambda: review.slider.value() > 8050)
        self.assertFalse(review.demo.video.image.isNull())
        review.play.click()
        paused = review.slider.value()
        QTest.qWait(80)
        self.assertEqual(review.slider.value(), paused)
        review.play.click()
        self.wait_for(lambda: review.slider.value() < 500)
        self.assertEqual(review.patient.image.pixelColor(0, 0).red(), 10)
        self.wait_for(lambda: review.demo.player.position() > 100)

    def test_review_only_above_limit_and_clear_on_retry(self):
        self.publish(target=4)
        self.start()
        page = self.page
        for number, knee in enumerate((1., 0., 1., 0.), 1):
            for y in [0.5] * 20 + [0.6] * 15 + [0.5] * 10:
                frame = np.full((48, 64, 3), number * 50, dtype=np.uint8)
                page.camera_preview.live_frame.emit(self.now + 50, frame)
                self.feed([y], knee=knee, missing=number == 4)
        self.wait_for(lambda: page.phase == "results")
        self.assertTrue(page.results.review_section.isVisible())
        self.assertEqual(sorted(page.recordings.clips), [1, 3])
        review_button = next(button for button in page.results.review_section.findChildren(QPushButton)
                             if button.accessibleName() == "Review rep 3")
        review_button.click()
        review = page.review
        self.assertIs(page.stack.currentWidget(), review)
        self.assertEqual(review.selector.currentData(), 3)
        self.assertTrue(review.play.isVisible())
        self.assertEqual(review.play.size().width(), review.play.size().height())
        self.assertEqual(review.play.geometry().center().x(), review.videos.width() // 2 - 1)
        self.assertGreater(review.play.geometry().center().y(), review.videos.height() // 2)
        self.assertEqual(review.play.accessibleName(), "Pause")
        self.wait_for(lambda: review.slider.maximum() > 0 and not review.demo.video.image.isNull())
        review.play.click()
        self.assertEqual(review.play.accessibleName(), "Play")
        self.assertFalse(review.demo.player.isPlaying())
        for index, number in enumerate((1, 3)):
            review.selector.setCurrentIndex(index)
            self.assertEqual(review.selector.currentData(), number)
            review.slider.setValue(review.slider.maximum() // 2)
            self.assertEqual(review.patient.image.pixelColor(0, 0).red(), number * 50)
        review.back.click()
        self.assertIs(page.stack.currentWidget(), page.results)
        self.assertTrue(review.patient.image.isNull())
        page.results.retry.click()
        self.assertFalse(page.recordings.clips)
        self.feed([0.5])
        self.wait_for(lambda: page.phase == "running")
        self.squat()
        page.finish()
        self.wait_for(lambda: page.phase == "results")
        self.assertTrue(page.results.review_section.isHidden())

    def test_target_and_ordered_results(self):
        logs = self.state.directory / "timings"
        self.enterContext(patch.dict(os.environ, SIIT_TIMING_DIR=str(logs)))
        self.publish()
        page = self.page
        self.start()
        self.squat()
        self.assertEqual(page.progress.value(), 1)
        self.squat(knee=1.0)
        self.squat(missing=True)
        self.squat()
        self.assertEqual(page.completed, 3)
        self.wait_for(lambda: page.phase == "results")
        results_path, = logs.glob("*_practice_results_*.json")
        report = json.loads(results_path.read_text())
        self.assertEqual(report["parameters"]["repetitions"], 3)
        self.assertGreaterEqual(report["parameters"]["assessment_wait_ms"], 0)
        self.assertTrue(report["parameters"]["history_available"])
        for name in ("record_session", "update_chart", "prepare_display", "switch_page"):
            self.assertEqual(report["stages"][name]["calls"], 1)
        self.assertEqual(page.results.score.results, [page.assessments[i] for i in (1, 2, 3)])
        self.assertIn("Great start", page.results.comment.text())
        expected = sum(page.assessments[i].score(page.routine.dtw_threshold) for i in (1, 2)) / 2
        self.assertEqual(page.results.chart.history.scores, [expected])
        self.assertEqual(page.results.score.score, expected)
        with closing(page.history.connect()) as db:
            saved = db.execute("SELECT rep_number, distance, reason, score FROM practice_repetitions ORDER BY rep_number").fetchall()
        self.assertEqual(saved, [(i, page.assessments[i].distance, page.assessments[i].reason,
                                  page.assessments[i].score(page.routine.dtw_threshold)) for i in (1, 2, 3)])
        self.assertFalse(page.results.chart.grab().isNull())
        self.assertIsNone(page.worker)
        page.results.retry.click()
        self.assertEqual(page.history.start, 1)
        self.assertEqual(page.completed, 0)
        self.assertEqual(page.progress.value(), 0)
        self.assertIsNotNone(page.routine)
        page.clear_selection()
        self.assertIsNone(page.worker)
        self.assertIsNone(page.routine)

    def test_auto_and_legacy_other_use_the_demo_to_count_and_score(self):
        builder = SequenceBuilder()
        frames = []
        for i in range(31):
            result = pose()
            result.pose_world_landmarks[0][16].z = max(0, 1 - abs(i - 15) / 10)
            builder.append(i * 50, result)
            frames.append(result)
        for row, exercise in enumerate(("auto", "other")):
            with self.subTest(exercise=exercise):
                routine = self.publish(target=10, exercise=exercise)
                routine.motion_template.write_bytes(builder.finish().to_bytes())
                page = self.page
                page.items.setCurrentRow(row)
                self.assertEqual(page.target.value(), 10)
                page.target.setValue(1)
                self.feed([.5])
                self.wait_for(lambda: page.phase == "running")
                for result in frames:
                    self.now += 50
                    page.camera_preview.sample.emit(self.now, result)
                self.wait_for(lambda: page.phase == "results")
                self.assertEqual(page.progress.value(), 1)
                self.assertEqual(len(page.results.score.results), 1)
                self.assertTrue(page.results.score.results[0].matched(routine.dtw_threshold))
                page.clear_selection()

    def test_patient_target_is_local_to_practice_and_can_be_changed_on_retry(self):
        routine = self.publish(target=7)
        path = routine.video_path.with_suffix(".json")
        saved = path.read_bytes()
        page = self.page
        self.assertFalse(page.progress.isVisible())
        page.items.setCurrentRow(0)
        self.assertTrue(page.progress.isVisible())
        self.assertEqual((page.target.minimum(), page.target.maximum()), (1, 100))
        self.assertEqual(page.target.value(), 7)
        page.progress.increase.click()
        self.assertEqual(page.target.value(), 8)
        page.progress.decrease.click()
        self.assertEqual(page.target.value(), 7)
        page.target.setValue(2)
        self.assertEqual(page.progress.maximum(), 2)
        self.assertEqual(page.progress.text(), "0 / 2")
        self.feed([.5])
        self.wait_for(lambda: page.phase == "running")
        self.assertNotIn("0.40", page.reference.text())
        self.assertTrue(page.target.isEnabled())
        self.squat()
        self.squat()
        self.wait_for(lambda: page.phase == "results")
        self.assertEqual(len(page.results.score.results), 2)
        page.results.retry.click()
        self.assertTrue(page.target.isEnabled())
        self.assertEqual(page.target.value(), 2)
        page.target.setValue(4)
        self.assertEqual(page.progress.text(), "0 / 4")
        page.practice_back.click()
        self.assertFalse(page.progress.isVisible())
        page.items.setCurrentRow(0)
        self.assertEqual(page.target.value(), 7)
        self.assertEqual(self.state.routines[0].target_reps, 7)
        self.assertEqual(path.read_bytes(), saved)

    def test_early_finish_and_partial_result(self):
        self.publish()
        self.page.items.setCurrentRow(0)
        self.page.target.setValue(5)
        self.start()
        self.assertFalse(self.page.end.isEnabled())
        self.page.end.click()
        self.assertEqual(self.page.phase, "running")
        self.squat(missing=True)
        self.assertTrue(self.page.end.isEnabled())
        self.page.end.click()
        self.wait_for(lambda: self.page.phase == "results")
        self.assertEqual(len(self.page.results.score.results), 1)

    def test_old_routine_without_template_is_hidden_and_not_modified(self):
        routine = self.publish(template=False)
        path = routine.video_path.with_suffix(".json")
        original = json.dumps({"name": "Old"})
        path.write_text(original)
        state = AppState(self.state.directory)
        routine, = state.routines
        self.assertIsNone(routine.exercise)
        self.assertEqual(routine.target_reps, 10)
        page = PatientPage(state, lambda _: None)
        self.addCleanup(page.close)
        page.show()
        self.assertEqual(page.items.count(), 0)
        self.assertEqual(path.read_text(), original)
        self.assertFalse(path.with_suffix(".template").exists())

    def test_switch_while_extracting_ignores_old_reference(self):
        first = self.publish()
        self.publish(exercise="other")
        first.motion_template.unlink()
        entered = Event()

        def slow_load(path, *, cancelled):
            entered.set()
            for _ in range(500):
                if cancelled():
                    raise InterruptedError()
                QTest.qSleep(1)
            raise RuntimeError("Interrupted too late")

        with patch("core.practice.extract_sequence", side_effect=slow_load):
            self.page.items.setCurrentRow(0)
            self.assertTrue(entered.wait(2))
            self.page.items.setCurrentRow(1)
        QTest.qWait(10)
        self.assertIsNotNone(self.page.worker)
        self.assertFalse(self.page.ready)
        self.assertEqual(self.page.routine.exercise, "other")

    def test_demo_playback_and_release(self):
        self.publish()
        self.page.items.setCurrentRow(0)
        demo = self.page.demo
        self.wait_for(lambda: demo.player.position() > 0)
        self.assertTrue(demo.player.isPlaying())
        self.assertEqual(demo.player.loops(), -1)
        self.page.practice_back.click()
        self.assertTrue(demo.player.source().isEmpty())

    def test_routine_id_and_missing_template(self):
        self.publish(exercise="other")
        routine = self.publish(target=5)
        self.page.items.setCurrentRow(0)
        self.assertIsNotNone(self.page.worker)
        routine.motion_template.unlink()
        with patch("core.practice.extract_sequence", return_value=reference()) as extract:
            self.page.items.setCurrentRow(1)
            self.wait_for(lambda: self.page.ready)
            extract.assert_called_once()
        self.assertEqual(self.page.routine.routine_id, routine.routine_id)
        self.assertEqual(self.page.progress.maximum(), 5)
        self.page.hide()
        self.assertIsNone(self.page.worker)
        self.assertTrue(self.page.demo.player.source().isEmpty())

    def test_corrupt_template_blocks_start(self):
        routine = self.publish()
        routine.motion_template.write_bytes(b"broken")
        self.page.items.setCurrentRow(0)
        self.feed([0.5])
        self.wait_for(lambda: "Cannot compare" in self.page.reference.text())
        self.assertNotEqual(self.page.phase, "running")

    def test_threshold_is_inclusive(self):
        results = [Assessment(0.4), Assessment(0.401), Assessment(None, "gap")]
        totals = summarize(results, 0.4)
        self.assertEqual((totals.matched, totals.missed, totals.unavailable), (1, 1, 1))
        self.assertEqual(totals.rate, 0.5)
        self.assertIsNone(summarize([], 0.4).rate)
