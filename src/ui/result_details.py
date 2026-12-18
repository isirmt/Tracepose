"""Bottom sheet with the per-repetition results of the current session."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView, QFrame, QHeaderView, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ui.button import Button


class ResultDetails(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()
        self.panel = QFrame()
        self.panel.setObjectName("saveProgressPanel")
        body = QVBoxLayout(self.panel)
        body.setContentsMargins(24, 18, 24, 20)
        header = QHBoxLayout()
        title = QLabel("Rep details")
        title.setObjectName("saveProgressTitle")
        header.addWidget(title)
        header.addStretch()
        self.close_button = Button()
        self.close_button.setObjectName("closeDetailButton")
        self.close_button.setFixedSize(40, 40)
        self.close_button.set_icon("x-dark", 20)
        self.close_button.setAccessibleName("Close details")
        self.close_button.setToolTip("Close")
        self.close_button.clicked.connect(self.close_sheet)
        header.addWidget(self.close_button)
        body.addLayout(header)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Rep", "Distance", "Result", "Score", "Details"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        body.addWidget(self.table, 1)
        layout.addWidget(self.panel)
        self.hide()

    def set_results(self, results, threshold):
        self.table.setRowCount(len(results))
        for row, result in enumerate(results):
            status = "Not evaluated" if result.distance is None else (
                "Matched" if result.matched(threshold) else "Above limit")
            score = result.score(threshold)
            values = (f"Rep #{row + 1}", "—" if result.distance is None else f"{result.distance:.4f}",
                      status, "—" if score is None else str(score), result.reason)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter if column < 4 else
                                      Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, column, item)
        self.table.setColumnHidden(4, not any(result.reason.strip() for result in results))
        self.table.scrollToTop()

    def open_sheet(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.close_button.setFocus()

    def close_sheet(self):
        self.hide()
        self.parentWidget().detail.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.panel.setFixedHeight(max(180, self.height() // 2))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_sheet()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 110))
