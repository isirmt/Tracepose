"""Shared page title with an optional icon."""

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget


class PageTitle(QWidget):
    def __init__(self, text: str, icon: str | None = None, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        if icon:
            icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / f"{icon}.svg"
            icon_label = QLabel()
            icon_label.setPixmap(QIcon(str(icon_path)).pixmap(24, 24))
            layout.addWidget(icon_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.label = QLabel(text)
        self.label.setObjectName("heading")
        layout.addWidget(self.label)
        layout.addStretch()
