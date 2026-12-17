"""Bottom sheet shown while routine clips are being saved."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QFrame, QLabel, QPlainTextEdit, QProgressBar, QVBoxLayout, QWidget


class SaveProgress(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addStretch()
        self.panel = QFrame()
        self.panel.setObjectName("saveProgressPanel")
        body = QVBoxLayout(self.panel)
        body.setContentsMargins(28, 22, 28, 22)
        body.setSpacing(12)
        title = QLabel("Saving routine")
        title.setObjectName("saveProgressTitle")
        body.addWidget(title)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Routine saving progress")
        body.addWidget(self.progress)
        self.log = QPlainTextEdit()
        self.log.setObjectName("saveProgressLog")
        self.log.setReadOnly(True)
        self.log.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body.addWidget(self.log, 1)
        layout.addWidget(self.panel)
        self.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.panel.setFixedHeight(max(180, self.height() // 2))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 110))

    def begin(self, count):
        self.progress.setRange(0, count * 2 + 1)
        self.progress.setValue(0)
        self.log.clear()
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()

    def step(self, value, message):
        self.progress.setValue(value)
        self.log.appendPlainText(message)
