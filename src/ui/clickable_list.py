"""A list that indicates which items can be selected."""

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import QListWidget


class ClickableList(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.viewport().setMouseTracking(True)
        self.viewport().installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.viewport():
            if event.type() == QEvent.Type.MouseMove:
                item = self.itemAt(event.position().toPoint())
                clickable = item is not None and bool(
                    item.flags() & Qt.ItemFlag.ItemIsEnabled
                    and item.flags() & Qt.ItemFlag.ItemIsSelectable
                )
                if clickable:
                    watched.setCursor(Qt.CursorShape.PointingHandCursor)
                else:
                    watched.unsetCursor()
            elif event.type() == QEvent.Type.Leave:
                watched.unsetCursor()
        return super().eventFilter(watched, event)
