"""End-of-session summary with separate counts for unavailable measurements."""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QHeaderView, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ui.button import Button
from ui.repetition_progress import PROGRESS_COLORS
from ui.score_chart import ScoreChart

from core.practice import encouragement, summarize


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
        self.chart = ScoreChart()
        layout.addWidget(self.chart, 1)
        self.table = QTableWidget(0, 5)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setHorizontalHeaderLabels(["Rep", "Distance", "Result", "Score", "Details"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        self.choose = Button("Choose another")
        self.choose.setObjectName("primaryButton")
        self.choose.set_icon("arrow-left")
        self.home = Button()
        self.home.setObjectName("homeButton")
        self.home.setFixedSize(44, 44)
        self.home.set_icon("house")
        self.home.setAccessibleName("Back to home")
        self.home.setToolTip("Back to home")
        self.review = Button("Review above limit")
        self.review.hide()
        self.review.setStyleSheet(
            "QPushButton { background-color: #b45309; border: none; color: white; }"
            "QPushButton:hover { background-color: #92400e; }"
        )
        self.retry = Button("Try again")
        self.retry.set_icon("rotate-ccw")
        buttons.addWidget(self.choose)
        buttons.addWidget(self.home)
        buttons.addStretch()
        buttons.addWidget(self.review)
        buttons.addStretch()
        buttons.addWidget(self.retry)
        layout.addLayout(buttons)

    def display(self, routine, results, target_reps, history):
        threshold = routine.dtw_threshold
        summary = summarize(results, threshold)
        self.review.setVisible(summary.missed > 0)
        status = "Target reached" if len(results) == target_reps else "Ended early"
        self.title.setText(f"{status}  ·  {routine.name}")
        rate = "—" if summary.rate is None else f"{summary.rate:.0%}"
        best = "—" if history.best is None else f"{history.best:.2f}/100"
        average = "?" if history.average is None else f"{history.average:.2f}/100"
        comment = encouragement(history.average, history.previous_best)
        if history.average is not None and history.start:
            delta = history.average - history.scores[history.start - 1]
            average += f" ({delta:+.2f} vs last)"
        self.chart.display(history)
        self.summary.setText(
            f"Completed  {len(results)} / {target_reps}     Match rate  {rate}\n"
            f"Matched  {summary.matched}     Above limit  {summary.missed}     "
            f"Not evaluated  {summary.unavailable}"
            f"\nSession average  {average}     Best average  {best}     {comment}"
            + ("" if history.available else "\nHistory unavailable or incomplete. Scores may not be saved.")
        )
        self.table.setRowCount(len(results))
        metrics = self.table.fontMetrics()
        has_details = any(result.reason.strip() for result in results)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        self.table.setColumnHidden(4, not has_details)
        if has_details:
            header.setMinimumSectionSize(-1)
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            header.setStretchLastSection(True)
        else:
            header.setMinimumSectionSize(metrics.horizontalAdvance("Not evaluated") + 28)
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, result in enumerate(results):
            distance = "—" if result.distance is None else f"{result.distance:.4f}"
            if result.distance is None:
                label, key = "Not evaluated", "not_evaluated"
            elif result.matched(threshold):
                label, key = "Matched", "matched"
            else:
                label, key = "Above limit", "above_limit"
            score = result.score(threshold)
            points = "—" if score is None else f"{score}/100"
            values = (str(row + 1), distance, label, points, result.reason)
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col in (2, 3):
                    item.setSizeHint(QSize(metrics.horizontalAdvance(value) + 28, metrics.height() + 8))
                if col < 4:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col == 2:
                    item.setBackground(QColor(PROGRESS_COLORS[key]))
                    item.setForeground(QColor("black" if key == "not_evaluated" else "white"))
                self.table.setItem(row, col, item)
        self.table.scrollToTop()
        self.note.setText(
            "A lower distance means a closer match to the demo. "
            "The rate excludes unevaluated reps. This is an experimental motion comparison."
        )
