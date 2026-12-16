"""End-of-session summary with separate counts for unavailable measurements."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QHeaderView, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from core.practice import summarize


class PracticeResults(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        self.title = QLabel()
        self.title.setObjectName("heading")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.summary = QLabel()
        self.summary.setObjectName("practiceSummary")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 4)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setHorizontalHeaderLabels(["Rep", "Distance", "Result", "Details"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        self.choose = QPushButton("Choose another")
        self.retry = QPushButton("Try again")
        self.retry.setObjectName("primaryButton")
        buttons.addWidget(self.choose)
        buttons.addStretch()
        buttons.addWidget(self.retry)
        layout.addLayout(buttons)

    def display(self, routine, results):
        threshold = routine.dtw_threshold
        summary = summarize(results, threshold)
        status = "Target reached" if len(results) == routine.target_reps else "Ended early"
        self.title.setText(f"{status}  ·  {routine.name}")
        rate = "—" if summary.rate is None else f"{summary.rate:.0%}"
        self.summary.setText(
            f"Completed  {len(results)} / {routine.target_reps}     Match rate  {rate}\n"
            f"Matched  {summary.matched}     Above limit  {summary.missed}     "
            f"Not evaluated  {summary.unavailable}"
        )
        self.table.setRowCount(len(results))
        for row, result in enumerate(results):
            distance = "—" if result.distance is None else f"{result.distance:.4f}"
            label = "Not evaluated"
            if result.distance is not None:
                label = "Matched" if result.matched(threshold) else "Above limit"
            for col, value in enumerate((str(row + 1), distance, label, result.reason)):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.table.scrollToTop()
        self.note.setText(
            f"Match = DTW distance ≤ {threshold:.2f}. Lower is closer to the demo. "
            "The rate excludes unevaluated reps. This is an experimental motion comparison."
        )
