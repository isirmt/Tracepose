"""Demonstration video page: choose a video, move through it, trim it, save it, remove saved ones."""

from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ui.button import BackButton, Button

from core.video_library import (
    VideoError,
    delete_video,
    ffmpeg_available,
    list_videos,
    save_video,
    video_path,
)
from models.app_state import AppState
from ui.routes import Page

MIN_CLIP_MS = 100  # shortest clip allowed
SKIP_MS = 5000     # how far the -5s / +5s buttons jump


def fmt(ms: int) -> str:
    """milliseconds -> m:ss.s"""
    seconds = ms / 1000
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


class DemoVideoPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.path = None       # video that is on screen
        self.is_new = False    # True = picked from the computer, not saved yet

        # player
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget()
        self.player.setVideoOutput(self.video)
        self.player.durationChanged.connect(self.on_duration)
        self.player.positionChanged.connect(self.on_position)

        # move through the video
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.sliderMoved.connect(self.player.setPosition)
        self.time_label = QLabel("0:00.0 / 0:00.0")

        # buttons
        choose_button = Button("Choose video")
        choose_button.set_icon("file-up")
        choose_button.clicked.connect(self.choose_video)
        self.play_button = Button("Play")
        self.play_button.set_icon("play")
        self.play_button.clicked.connect(self.toggle_play)
        back_5_button = Button("-5s")
        back_5_button.clicked.connect(lambda: self.skip(-SKIP_MS))
        forward_5_button = Button("+5s")
        forward_5_button.clicked.connect(lambda: self.skip(SKIP_MS))
        self.save_button = Button("Save")
        self.save_button.clicked.connect(self.save)
        remove_button = Button("Remove selected")
        remove_button.clicked.connect(self.remove_selected)
        back_button = BackButton()
        back_button.clicked.connect(lambda: navigate(Page.DOCTOR))

        # trim sliders (values are in milliseconds)
        self.start_slider = QSlider(Qt.Orientation.Horizontal)
        self.end_slider = QSlider(Qt.Orientation.Horizontal)
        self.start_slider.valueChanged.connect(self.on_start_moved)
        self.end_slider.valueChanged.connect(self.on_end_moved)
        self.trim_label = QLabel("")

        # saved videos
        self.saved_list = QListWidget()
        self.saved_list.itemClicked.connect(self.open_saved)

        self.status = QLabel("")
        self.status.setWordWrap(True)

        # layout
        seek_row = QHBoxLayout()
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.time_label)

        buttons = QHBoxLayout()
        buttons.addWidget(choose_button)
        buttons.addWidget(back_5_button)
        buttons.addWidget(self.play_button)
        buttons.addWidget(forward_5_button)
        buttons.addWidget(self.save_button)

        left = QVBoxLayout()
        left.addWidget(self.video, 1)
        left.addLayout(seek_row)
        left.addLayout(buttons)
        left.addWidget(QLabel("Start"))
        left.addWidget(self.start_slider)
        left.addWidget(QLabel("End"))
        left.addWidget(self.end_slider)
        left.addWidget(self.trim_label)
        left.addWidget(self.status)
        left.addWidget(back_button, alignment=Qt.AlignmentFlag.AlignLeft)

        right = QVBoxLayout()
        right.addWidget(QLabel("Demonstration video"))
        right.addWidget(QLabel("Saved videos"))
        right.addWidget(self.saved_list, 1)
        right.addWidget(remove_button)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 9, 12)
        layout.addLayout(left, 2)
        layout.addLayout(right, 1)

        self.set_trim_enabled(False)

    # ---------- page shown / hidden ----------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_list()
        if not ffmpeg_available():
            self.status.setText("ffmpeg was not found, so trimming will not work.")

    def hideEvent(self, event) -> None:
        self.player.pause()
        self.play_button.setText("Play")
        self.play_button.set_icon("play")
        super().hideEvent(event)

    # ---------- choosing and opening ----------
    def choose_video(self) -> None:
        file, _ = QFileDialog.getOpenFileName(
            self, "Choose a video", "", "Videos (*.mp4 *.webm *.mov)"
        )
        if file:
            self.load(file, is_new=True)

    def open_saved(self, item) -> None:
        try:
            self.load(str(video_path(item.text())), is_new=False)
        except VideoError as e:
            QMessageBox.warning(self, "Video", str(e))

    def load(self, path: str, is_new: bool) -> None:
        self.path = path
        self.is_new = is_new
        self.player.setSource(QUrl.fromLocalFile(path))
        self.set_trim_enabled(is_new)
        self.status.setText("" if is_new else "This video is already saved.")

    def unload(self) -> None:
        """Let go of the video, so the file can be deleted (Windows locks open files)."""
        self.player.stop()
        self.player.setSource(QUrl())
        self.path = None
        self.is_new = False
        for slider in (self.seek_slider, self.start_slider, self.end_slider):
            slider.setRange(0, 0)
        self.time_label.setText("0:00.0 / 0:00.0")
        self.play_button.setText("Play")
        self.play_button.set_icon("play")
        self.set_trim_enabled(False)
        QApplication.processEvents()

    # ---------- player ----------
    def toggle_play(self) -> None:
        if self.path is None:
            return
        if self.player.isPlaying():
            self.player.pause()
            self.play_button.setText("Play")
            self.play_button.set_icon("play")
            return
        start, end = self.start_slider.value(), self.end_slider.value()
        if self.is_new and not (start <= self.player.position() < end):
            self.player.setPosition(start)
        self.player.play()
        self.play_button.setText("Pause")
        self.play_button.set_icon("pause")

    def skip(self, delta_ms: int) -> None:
        """Jump forward (+) or backward (-) in the video."""
        if self.path is None:
            return
        new_position = self.player.position() + delta_ms
        self.player.setPosition(max(0, min(self.player.duration(), new_position)))

    def on_duration(self, duration: int) -> None:
        if duration <= 0:
            return
        for slider in (self.seek_slider, self.start_slider, self.end_slider):
            slider.blockSignals(True)
            slider.setRange(0, duration)
            slider.blockSignals(False)
        self.start_slider.setValue(0)
        self.end_slider.setValue(duration)
        self.update_trim_label()
        self.play_button.setText("Play")
        self.play_button.set_icon("play")

    def on_position(self, position: int) -> None:
        # move the seek bar along (unless the user is dragging it)
        if not self.seek_slider.isSliderDown():
            self.seek_slider.setValue(position)
        self.time_label.setText(f"{fmt(position)} / {fmt(self.player.duration())}")

        # stop at the end handle while previewing a new video
        if self.is_new and self.player.isPlaying() and position >= self.end_slider.value():
            self.player.pause()
            self.player.setPosition(self.start_slider.value())
            self.play_button.setText("Play")
            self.play_button.set_icon("play")

    # ---------- trimming ----------
    def set_trim_enabled(self, enabled: bool) -> None:
        self.start_slider.setEnabled(enabled)
        self.end_slider.setEnabled(enabled)
        self.save_button.setEnabled(enabled)
        if not enabled:
            self.trim_label.setText("")

    def on_start_moved(self, value: int) -> None:
        if value > self.end_slider.value() - MIN_CLIP_MS:
            self.start_slider.setValue(max(0, self.end_slider.value() - MIN_CLIP_MS))
            return
        self.player.setPosition(value)  # show the frame at the start point
        self.update_trim_label()

    def on_end_moved(self, value: int) -> None:
        if value < self.start_slider.value() + MIN_CLIP_MS:
            self.end_slider.setValue(self.start_slider.value() + MIN_CLIP_MS)
            return
        self.player.setPosition(value)  # show the frame at the end point
        self.update_trim_label()

    def update_trim_label(self) -> None:
        start, end = self.start_slider.value(), self.end_slider.value()
        self.trim_label.setText(
            f"Start {fmt(start)}   End {fmt(end)}   Length {fmt(end - start)}"
        )

    # ---------- saving and removing ----------
    def save(self) -> None:
        if self.path is None or not self.is_new:
            return
        start = self.start_slider.value()
        end = self.end_slider.value()
        duration = self.start_slider.maximum()
        was_cut = start > 0 or end < duration

        self.player.pause()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if was_cut:
                saved = save_video(self.path, start / 1000, end / 1000)
            else:
                saved = save_video(self.path)
        except VideoError as e:
            QMessageBox.warning(self, "Could not save", str(e))
            return
        finally:
            QApplication.restoreOverrideCursor()

        self.refresh_list()
        self.load(str(saved), is_new=False)
        self.status.setText(f"Saved as {saved.name}")

    def remove_selected(self) -> None:
        item = self.saved_list.currentItem()
        if item is None:
            QMessageBox.information(self, "Remove", "Click a saved video in the list first.")
            return
        name = item.text()

        answer = QMessageBox.question(
            self,
            "Remove video",
            f"Remove {name}? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            # if this video is open in the player, let go of it first
            if self.path is not None and Path(self.path).resolve() == video_path(name).resolve():
                self.unload()
            delete_video(name)
        except VideoError as e:
            QMessageBox.warning(self, "Could not remove", str(e))
            return

        self.refresh_list()
        self.status.setText(f"Removed {name}")

    def refresh_list(self) -> None:
        self.saved_list.clear()
        self.saved_list.addItems(list_videos())
