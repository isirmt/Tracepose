"""Bottom sheet with the per-repetition results of the current session."""

import csv
import re
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QHeaderView, QHBoxLayout, QLabel, QMessageBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ui.button import Button
from core.practice_csv import export_practice_csv


def export_filename(name, recorded_at):
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:60].rstrip(" .") or "routine"
    try:
        timestamp = datetime.fromisoformat(recorded_at.replace("Z", "+00:00")).astimezone()
    except (AttributeError, TypeError, ValueError):
        timestamp = datetime.now().astimezone()
    return f"practice_{safe_name}_{timestamp:%Y-%m-%d_%H-%M-%S}.csv"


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
        self.export = Button("Export CSV")
        self.export.set_icon("arrow-down-to-line")
        self.export.clicked.connect(self.export_csv)
        header.addWidget(self.export)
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
        self.table.setObjectName("resultDetailsTable")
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

    def set_results(self, results, threshold, *, routine=None, target_reps=None, recorded_at=None):
        self.results = list(results)
        self.routine, self.target_reps, self.recorded_at = routine, target_reps, recorded_at
        self.export.setEnabled(routine is not None)
        self.table.setRowCount(len(self.results))
        for row, result in enumerate(self.results):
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
        self.table.setColumnHidden(4, not any(result.reason.strip() for result in self.results))
        self.table.scrollToTop()

    def export_csv(self):
        if self.routine is None:
            return
        directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        filename = export_filename(self.routine.name, self.recorded_at)
        path, _ = QFileDialog.getSaveFileName(self, "Export practice results", str(Path(directory) / filename),
                                              "CSV files (*.csv)")
        if not path:
            return
        if not Path(path).suffix:
            path += ".csv"
        try:
            export_practice_csv(path, self.routine, self.results, self.target_reps, self.recorded_at)
        except (OSError, UnicodeError, csv.Error) as error:
            QMessageBox.warning(self, "Export failed", f"Could not export the CSV: {error}")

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
