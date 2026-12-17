"""Shared push button with a pointer cursor."""

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QPushButton


class Button(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class BackButton(Button):
    def __init__(self, text="Back", parent=None):
        super().__init__(text, parent)
        self.setObjectName("backButton")
        self.setFixedSize(120, 44)
        self.setIcon(QIcon(str(Path(__file__).resolve().parent.parent / "assets" / "icons" / "arrow-left.svg")))
        self.setIconSize(QSize(18, 18))
        self.setStyleSheet(Path(__file__).with_name("styles.qss").read_text(encoding="utf-8"))
