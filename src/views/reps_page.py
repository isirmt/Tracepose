"""Watch each saved repetition of a routine."""
import filecmp

from PyQt6.QtCore import QSignalBlocker, Qt, QTimer, QUrl
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.button import BackButton
from ui.clickable_list import ClickableList
from ui.clip_timeline import SeekTimeline
from ui.routes import Page
from ui.routine_banner import RoutineBanner
from ui.video_preview import VideoPreview


def rep_clips(routine, directory):
    """The saved rep videos in reps/<routine ID>."""
    folder = directory / "reps" / routine.routine_id
    if not folder.is_dir():
        _adopt(routine, directory, folder)
    return sorted(folder.glob("rep*.mp4"), key=lambda f: int(f.stem[3:]))


def _adopt(routine, directory, target):
    """Rename a folder made by the earlier version, which had a random name."""
    folders = sorted((directory / "reps").glob("*"), key=lambda f: f.stat().st_mtime, reverse=True)
    for folder in folders:
        if (directory / f"routine-{folder.name}.json").exists():
            continue  # belongs to another routine
        if any(filecmp.cmp(routine.video_path, clip, shallow=False) for clip in folder.glob("rep*.mp4")):
            try:
                folder.rename(target)
            except OSError:
                pass  # in use; tried again next time
            return


class RepsPage(QWidget):
    def __init__(self, state, navigate):
        super().__init__()
        self.state = state
        self.state.viewing = None  # the routine chosen on the Doctor page
        self.clips = []
        self.setObjectName("styledPage")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.title = RoutineBanner()
        outer.addWidget(self.title)
        layout = QVBoxLayout()
        layout.setContentsMargins(12, 9, 9, 12)
        outer.addLayout(layout, 1)
        row = QHBoxLayout()
        self.items = ClickableList()
        self.items.setObjectName("repList")
        self.items.currentRowChanged.connect(self.play)
        self.items.itemClicked.connect(lambda _: self.play(self.items.currentRow()))  # replay
        row.addWidget(self.items, 1)
        video = VideoPreview()
        video.start_time.hide()
        video.end_time.hide()
        self.player = QMediaPlayer(self)
        self.player.setLoops(QMediaPlayer.Loops.Infinite.value)
        self.player.setVideoSink(video.sink)
        video_column = QVBoxLayout()
        video_column.addWidget(video, 1)
        self.timeline = SeekTimeline(compact=True)
        self.pending_seek = None
        self.seek_timer = QTimer(self)
        self.seek_timer.setSingleShot(True)
        self.seek_timer.setInterval(40)
        self.seek_timer.timeout.connect(self.flush_seek)
        self.resume_after_seek = False
        self.timeline.seekStarted.connect(self.start_seek)
        self.timeline.valueChanged.connect(self.request_seek)
        self.timeline.seekFinished.connect(self.finish_seek)
        self.player.durationChanged.connect(self.timeline.setMaximum)
        self.player.positionChanged.connect(self.update_position)
        video_column.addWidget(self.timeline)
        row.addLayout(video_column, 4)
        layout.addLayout(row, 1)
        back = BackButton()
        back.clicked.connect(lambda: navigate(Page.DOCTOR))
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)

    def showEvent(self, event):
        super().showEvent(event)
        routine = self.state.viewing
        if routine is None:
            return
        self.title.setText(routine.name)
        self.clips = rep_clips(routine, self.state.directory)
        self.items.clear()
        self.items.addItems([f"Rep #{number}" for number in range(1, len(self.clips) + 1)])
        selected = 0
        for index, clip in enumerate(self.clips):
            try:
                if filecmp.cmp(routine.video_path, clip, shallow=False):
                    selected = index
                    break
            except OSError:
                continue
        self.items.setCurrentRow(selected)

    def play(self, row):
        if 0 <= row < len(self.clips):
            self.seek_timer.stop()
            self.pending_seek = None
            self.resume_after_seek = False
            self.timeline.set_source(self.clips[row])
            self.player.setSource(QUrl.fromLocalFile(str(self.clips[row])))
            self.player.setPosition(0)
            self.player.play()

    def start_seek(self):
        self.resume_after_seek = self.player.isPlaying()
        if self.resume_after_seek:
            self.player.pause()

    def request_seek(self, position):
        if not self.timeline.isSliderDown():
            self.player.setPosition(position)
        elif not self.seek_timer.isActive():
            self.player.setPosition(position)
            self.seek_timer.start()
        else:
            self.pending_seek = position

    def flush_seek(self):
        if self.pending_seek is not None:
            position, self.pending_seek = self.pending_seek, None
            self.player.setPosition(position)
            self.seek_timer.start()

    def finish_seek(self, position):
        self.seek_timer.stop()
        self.pending_seek = None
        self.player.setPosition(position)
        if self.resume_after_seek:
            self.player.play()
        self.resume_after_seek = False

    def update_position(self, position):
        if not self.timeline.isSliderDown():
            with QSignalBlocker(self.timeline):
                self.timeline.setValue(position)

    def hideEvent(self, event):
        self.seek_timer.stop()
        self.pending_seek = None
        self.resume_after_seek = False
        self.player.stop()
        self.player.setSource(QUrl())
        self.timeline.set_source(None)
        super().hideEvent(event)
