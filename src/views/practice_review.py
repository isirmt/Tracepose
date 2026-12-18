"""Session-only replay of repetitions alongside the reference video."""

from bisect import bisect_right
from collections import deque

import cv2
from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from ui.button import Button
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
        self.clips = {}
        self.demo = RoutineDemo()
        self.patient = VideoPreview()
        self.patient.start_time.hide()
        self.patient.end_time.hide()
        self.selector = QComboBox()
        self.selector.currentIndexChanged.connect(self.select_rep)
        self.caption = QLabel()
        self.back = Button("Back to results")
        self.play = Button("Pause")
        self.play.clicked.connect(self.toggle)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        player = self.demo.player
        player.durationChanged.connect(self.slider.setMaximum)
        player.positionChanged.connect(self.render)
        player.playbackStateChanged.connect(self.update_play)
        self.slider.valueChanged.connect(player.setPosition)

        layout = QVBoxLayout(self)
        title = QLabel("Review above limit")
        title.setObjectName("heading")
        layout.addWidget(title)
        layout.addWidget(QLabel("Both videos follow the same progress from start to finish."))
        labels = QHBoxLayout()
        labels.addWidget(QLabel("Demo"), 1)
        labels.addWidget(self.selector, 1)
        layout.addLayout(labels)
        videos = QHBoxLayout()
        videos.addWidget(self.demo, 1)
        videos.addWidget(self.patient, 1)
        layout.addLayout(videos, 1)
        layout.addWidget(self.caption)
        controls = QHBoxLayout()
        for widget in (self.back, self.play, self.slider):
            controls.addWidget(widget)
        layout.addLayout(controls)

    def display(self, routine, clips):
        self.clips = clips
        self.selector.clear()
        for number in sorted(clips):
            self.selector.addItem(f"Your rep {number}  ·  Above limit", number)
        self.demo.select(routine)

    def clear(self):
        self.demo.select(None)
        self.selector.clear()
        self.clips = {}
        self.patient.clear()

    def select_rep(self):
        self.patient.clear()
        frames = self.clips.get(self.selector.currentData())
        self.caption.setText("" if frames else "No camera footage available for this rep.")
        self.demo.player.setPosition(0)
        self.render(0)

    def toggle(self):
        player = self.demo.player
        if player.isPlaying():
            player.pause()
        else:
            player.play()

    def update_play(self, state):
        self.play.setText("Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "Play")

    def render(self, position):
        if not self.slider.isSliderDown():
            with QSignalBlocker(self.slider):
                self.slider.setValue(position)
        frames = self.clips.get(self.selector.currentData())
        if not frames:
            return
        progress = position / max(1, self.demo.player.duration())
        timestamp = frames[0][0] + progress * (frames[-1][0] - frames[0][0])
        index = bisect_right(frames, timestamp, key=lambda frame: frame[0]) - 1
        self.patient.image = QImage.fromData(frames[max(0, index)][1])
        self.patient.update()
