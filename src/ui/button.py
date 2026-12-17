"""Shared push button with a pointer cursor."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QPushButton
from pathlib import Path


class Button(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class BackButton(Button):
    def __init__(self, text="Back", parent=None):
        super().__init__(text, parent)
        self.setObjectName("backButton")
        self.setFixedSize(120, 44)
        self.setStyleSheet(Path(__file__).with_name("styles.qss").read_text(encoding="utf-8"))
