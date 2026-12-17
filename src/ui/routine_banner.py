"""Full-width heading showing the selected routine name."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel


class RoutineBanner(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("routineBanner")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
