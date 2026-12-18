"""Session-only replay of repetitions alongside the reference video."""

from bisect import bisect_right
from collections import deque

import cv2
from PyQt6.QtCore import QElapsedTimer, QSignalBlocker, QTimer
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.timing import Measurement, stage
from ui.button import Button
from ui.clip_timeline import SeekTimeline
from ui.routine_demo import RoutineDemo
from ui.video_preview import VideoPreview


class ReviewClips:
    def __init__(self):
        self.recent = deque()
        self.clips = {}

    def capture(self, ms, rgb, window_ms):
        # Keep a rolling lead-in until the tracker identifies the rep boundaries.
        while self.recent and self.recent[0][0] < ms - window_ms:
            self.recent.popleft()
        if self.recent and ms - self.recent[-1][0] < 65:
            return
        scale = min(1, 640 / max(rgb.shape[:2]))
        if scale < 1:
            rgb = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        ok, data = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
                                [cv2.IMWRITE_JPEG_QUALITY, 75])
        if ok:
            self.recent.append((ms, data.tobytes()))

    def complete(self, number, rep):
        frames = [(ms - rep.start_ms, data) for ms, data in self.recent
                  if rep.start_ms <= ms <= rep.end_ms]
        # Sampling can skip the final frame. Keep the full detected duration.
        duration = rep.end_ms - rep.start_ms
        if frames and frames[-1][0] < duration:
            frames.append((duration, frames[-1][1]))
        self.clips[number] = frames
        while self.recent and self.recent[0][0] < rep.end_ms:
            self.recent.popleft()


class PracticeReview(QWidget):
    def __init__(self):
        super().__init__()
        self.review_time = None
        self.clips = {}
        self.demo = RoutineDemo()
        self.patient = VideoPreview()
        self.frame_index = None
        self.patient.start_time.hide()
        self.patient.end_time.hide()
        self.selector = QComboBox()
        self.selector.currentIndexChanged.connect(self.select_rep)
        self.caption = QLabel()
        self.back = Button("Back to results")
        self.play = Button("Pause")
        self.play.clicked.connect(self.toggle)
        self.slider = SeekTimeline()
        self.slider.setRange(0, 0)
        player = self.demo.player
        player.setLoops(1)
        self.demo.video.hold_last_frame = True
        self.tail_clock = QElapsedTimer()
        self.tail_start = 0
        self.in_tail = False
        self.resume_after_seek = False
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.advance)
        player.durationChanged.connect(self.update_duration)
        player.mediaStatusChanged.connect(self.media_status)
        self.slider.valueChanged.connect(self.seek)
        self.slider.seekStarted.connect(self.start_seek)
        self.slider.seekFinished.connect(self.finish_seek)

        layout = QVBoxLayout(self)
        title = QLabel("Review above limit")
        title.setObjectName("heading")
        layout.addWidget(title)
        layout.addWidget(QLabel("Both videos start together at normal speed. The shorter one waits at the end."))
        labels = QHBoxLayout()
        labels.addWidget(QLabel("Demo"), 1)
        labels.addWidget(self.selector, 1)
        layout.addLayout(labels)
        videos = QHBoxLayout()
        videos.addWidget(self.demo, 1)
        videos.addWidget(self.patient, 1)
        layout.addLayout(videos, 1)
        layout.addWidget(self.caption)
        layout.addWidget(self.slider)
        controls = QHBoxLayout()
        for widget in (self.back, self.play):
            controls.addWidget(widget)
        layout.addLayout(controls)

    def display(self, routine, clips, selected=-1):
        self.stop_timing()
        self.review_time = Measurement("practice_review", clips=len(clips),
                                       frames=sum(len(frames) for frames in clips.values()),
                                       durations_ms=[frames[-1][0] for frames in clips.values() if frames])
        self.clips = clips
        self.selector.clear()
        for number in sorted(clips):
            self.selector.addItem(f"Your rep {number}  ·  Above limit", number)
        index = self.selector.findData(selected)
        if index >= 0:
            self.selector.setCurrentIndex(index)
        self.demo.select(routine)
        self.slider.set_source(routine.video_path if routine else None)
        self.update_duration()
        self.set_playing(True)

    def stop_timing(self):
        if self.review_time is not None:
            self.review_time.finish()
            self.review_time = None

    def clear(self):
        self.stop_timing()
        self.set_playing(False)
        self.in_tail = False
        self.tail_clock.invalidate()
        self.resume_after_seek = False
        self.demo.select(None)
        self.demo.video.clear()
        self.slider.set_source(None)
        self.selector.clear()
        self.clips = {}
        self.patient.clear()

    def select_rep(self):
        self.frame_index = None
        self.patient.clear()
        frames = self.clips.get(self.selector.currentData())
        self.caption.setText("" if frames else "No camera footage available for this rep.")
        self.update_duration()
        self.seek(0)

    def update_duration(self):
        frames = self.clips.get(self.selector.currentData())
        with QSignalBlocker(self.slider):
            self.slider.setMaximum(max(self.demo.player.duration(), frames[-1][0] if frames else 0))

    def toggle(self):
        self.set_playing(not self.timer.isActive())

    def set_playing(self, playing):
        self.play.setText("Pause" if playing else "Play")
        if playing:
            self.timer.start()
            if self.in_tail:
                self.tail_clock.start()
            else:
                self.demo.player.play()
        else:
            self.timer.stop()
            if self.in_tail and self.tail_clock.isValid():
                self.tail_start += self.tail_clock.elapsed()
                self.tail_clock.invalidate()
            elif self.demo.player.isPlaying():
                self.demo.player.pause()

    def start_seek(self):
        self.resume_after_seek = self.timer.isActive()
        if self.resume_after_seek:
            self.set_playing(False)

    def finish_seek(self, position):
        self.seek(position)
        if self.resume_after_seek:
            self.set_playing(True)
        self.resume_after_seek = False

    def media_status(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self.timer.isActive():
            self.tail_start = self.demo.player.duration()
            self.in_tail = True
            self.tail_clock.start()

    def seek(self, position):
        player = self.demo.player
        self.tail_clock.invalidate()
        self.in_tail = False
        if player.duration() and position >= player.duration():
            player.pause()
            player.setPosition(player.duration() - 1)
            self.tail_start = position
            self.in_tail = True
            if self.timer.isActive():
                self.tail_clock.start()
        else:
            player.setPosition(position)
            if self.timer.isActive():
                player.play()
        self.render(position)

    def advance(self):
        # Follow the demo's actual playback clock, including any startup delay.
        # Only run an independent clock once the demo has finished.
        if self.in_tail:
            position = self.tail_start + self.tail_clock.elapsed()
            if position >= self.slider.maximum():
                self.seek(0)
                return
        else:
            position = self.demo.player.position()
        self.render(position)

    def render(self, position):
        if not self.slider.isSliderDown():
            with QSignalBlocker(self.slider):
                self.slider.setValue(position)
        frames = self.clips.get(self.selector.currentData())
        if not frames:
            return
        index = max(0, bisect_right(frames, position, key=lambda frame: frame[0]) - 1)
        if index == self.frame_index:
            return
        self.frame_index = index
        with stage("decode_jpeg", self.review_time):
            self.patient.image = QImage.fromData(frames[index][1])
        self.patient.update()
