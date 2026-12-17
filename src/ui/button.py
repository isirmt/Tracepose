"""Shared push button with a pointer cursor."""

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QPushButton


class Button(QPushButton):
    def __init__(self, *args, rounded=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.rounded = rounded
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.rounded:
            marker = "\n/* Button rounded radius */"
            stylesheet = self.styleSheet().split(marker, 1)[0]
            selector = f"QPushButton#{self.objectName()}" if self.objectName() else "QPushButton"
            self.setStyleSheet(f"{stylesheet}{marker}\n{selector} {{ border-radius: {self.height() // 2}px; }}")

    def set_icon(self, name, size=18):
        path = Path(__file__).resolve().parent.parent / "assets" / "icons" / f"{name}.svg"
        self.setIcon(QIcon(str(path)))
        self.setIconSize(QSize(size, size))


class BackButton(Button):
    def __init__(self, text="Back", parent=None):
        super().__init__(text, parent)
        self.setObjectName("backButton")
        self.setFixedSize(120, 44)
        self.set_icon("arrow-left")
        self.setStyleSheet(Path(__file__).with_name("styles.qss").read_text(encoding="utf-8"))
