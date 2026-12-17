"""Loop the selected doctor's clip independently of pose capture."""

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import QLabel, QStackedWidget, QVBoxLayout, QWidget

from ui.button import Button


class RoutineDemo(QWidget):
    def __init__(self):
        super().__init__()
        self.source = QUrl()
        self.player = QMediaPlayer(self)
        self.player.setLoops(QMediaPlayer.Loops.Infinite.value)
        self.video = QVideoWidget()
        self.player.setVideoOutput(self.video)
        self.placeholder = QLabel()
        self.placeholder.setTextFormat(Qt.TextFormat.PlainText)
        self.placeholder.setObjectName("placeholder")
        self.placeholder.setWordWrap(True)
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.screen = QStackedWidget()
        self.screen.addWidget(self.placeholder)
        self.screen.addWidget(self.video)
        self.play = Button("Play demo")
        self.play.set_icon("play")
        self.play.clicked.connect(self.toggle)
        self.player.errorOccurred.connect(self.error)
        self.player.playbackStateChanged.connect(self.update_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.screen, 1)
        layout.addWidget(self.play)

    def select(self, routine):
        self.player.stop()
        self.player.setSource(QUrl())
        self.source = QUrl.fromLocalFile(str(routine.video_path)) if routine else QUrl()
        self.play.setEnabled(routine is not None)
        self.screen.setCurrentWidget(self.placeholder)
        self.placeholder.setText("Play the doctor's demo to review one repetition." if routine else
                                 "Select a routine to watch the demo, or count squats without scoring.")

    def toggle(self):
        if self.player.isPlaying():
            self.player.pause()
        else:
            if self.player.source().isEmpty():
                self.screen.setCurrentWidget(self.video)
                self.player.setSource(self.source)
            self.player.play()

    def update_button(self):
        self.play.setText("Pause demo" if self.player.isPlaying() else "Play demo")
        self.play.set_icon("pause" if self.player.isPlaying() else "play")

    def error(self, error, message):
        self.play.setEnabled(False)
        self.placeholder.setText(f"Cannot play demo: {message}")
        self.screen.setCurrentWidget(self.placeholder)
