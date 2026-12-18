"""Shared push button with a pointer cursor."""

from pathlib import Path

from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QPushButton, QStyle, QStyleOptionButton


class Button(QPushButton):
    ICON_TEXT_GAP = 8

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

    def sizeHint(self):
        size = super().sizeHint()
        if self.text() and not self.icon().isNull():
            size.setWidth(size.width() + max(0, self.ICON_TEXT_GAP - 4))
        return size

    def paintEvent(self, event):
        if not self.text() or self.icon().isNull():
            super().paintEvent(event)
            return

        option = QStyleOptionButton()
        self.initStyleOption(option)
        icon = QIcon(option.icon)
        size = QSize(option.iconSize)
        extra = max(0, self.ICON_TEXT_GAP - 4)
        padded = QIcon()
        ratio = self.devicePixelRatioF()
        for mode in QIcon.Mode:
            for state in QIcon.State:
                canvas = QPixmap(round((size.width() + extra) * ratio), round(size.height() * ratio))
                canvas.setDevicePixelRatio(ratio)
                canvas.fill(Qt.GlobalColor.transparent)
                icon_painter = QPainter(canvas)
                x = extra if self.layoutDirection() == Qt.LayoutDirection.RightToLeft else 0
                icon.paint(icon_painter, QRect(x, 0, size.width(), size.height()),
                           Qt.AlignmentFlag.AlignCenter, mode, state)
                icon_painter.end()
                padded.addPixmap(canvas, mode, state)
        option.icon = padded
        option.iconSize = QSize(size.width() + extra, size.height())
        painter = QPainter(self)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)


class LinkButton(Button):
    """A button presented as an underlined text link."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, rounded=False, **kwargs)
        self._set_underlined(True)

    def _set_underlined(self, underlined):
        font = self.font()
        font.setUnderline(underlined)
        self.setFont(font)

    def enterEvent(self, event):
        self._set_underlined(False)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._set_underlined(True)
        super().leaveEvent(event)


class BackButton(Button):
    def __init__(self, text="Back", parent=None):
        super().__init__(text, parent)
        self.setObjectName("backButton")
        self.setFixedSize(120, 44)
        self.set_icon("arrow-left")
        self.setStyleSheet(Path(__file__).with_name("styles.qss").read_text(encoding="utf-8"))
