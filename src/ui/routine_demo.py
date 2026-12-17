"""Loop the selected doctor's clip independently of pose capture."""

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtWidgets import QLabel, QStackedWidget, QVBoxLayout, QWidget

from ui.video_preview import VideoPreview

class RoutineDemo(QWidget):
    def __init__(self):
        super().__init__()
        self.source = QUrl()
        self.player = QMediaPlayer(self)
        self.player.setLoops(QMediaPlayer.Loops.Infinite.value)
        self.video = VideoPreview()
        self.video.start_time.hide()
        self.video.end_time.hide()
        self.player.setVideoSink(self.video.sink)
        self.placeholder = QLabel()
        self.placeholder.setTextFormat(Qt.TextFormat.PlainText)
        self.placeholder.setObjectName("placeholder")
        self.placeholder.setWordWrap(True)
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.screen = QStackedWidget()
        self.screen.addWidget(self.placeholder)
        self.screen.addWidget(self.video)
        self.player.errorOccurred.connect(self.error)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.screen, 1)

    def select(self, routine):
        self.player.stop()
        self.player.setSource(QUrl())
        self.source = QUrl.fromLocalFile(str(routine.video_path)) if routine else QUrl()
        self.screen.setCurrentWidget(self.placeholder)
        self.placeholder.setText("Select a routine to watch the demo.")
        if routine:
            self.screen.setCurrentWidget(self.video)
            self.player.setSource(self.source)
            self.player.play()

    def error(self, error, message):
        self.placeholder.setText(f"Cannot play demo: {message}")
        self.screen.setCurrentWidget(self.placeholder)
