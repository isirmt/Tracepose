"""A visual summary of a practice session."""

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QImage
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from core.practice import encouragement
from ui.button import Button
from ui.routine_thumbnails import square_thumbnail
from ui.result_details import ResultDetails
from ui.score_badge import ScoreBadge
from ui.score_chart import ScoreChart


class PracticeResults(QWidget):
    reviewRequested = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        summary = QHBoxLayout()
        self.score = ScoreBadge(size=142)
        summary.addWidget(self.score)
        self.comment = QLabel()
        self.comment.setObjectName("resultComment")
        self.comment.setWordWrap(True)
        summary.addWidget(self.comment, 1)
        self.detail = Button("Detail")
        self.detail.set_icon("receipt-text")
        summary.addWidget(self.detail, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(summary)
        self.history_warning = QLabel("Could not save this session's results.")
        self.history_warning.setWordWrap(True)
        self.history_warning.hide()
        layout.addWidget(self.history_warning)

        self.chart = ScoreChart()
        layout.addWidget(self.chart, 1)

        self.review_area = QStackedWidget()
        self.review_area.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.review_section = QWidget()
        self.review_section.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        review_layout = QVBoxLayout(self.review_section)
        review_layout.setContentsMargins(0, 0, 0, 0)
        self.review_heading = QLabel("Check above-limit reps")
        self.review_heading.setObjectName("resultReviewHeading")
        review_layout.addWidget(self.review_heading)
        self.review_items = QHBoxLayout()
        self.review_items.setSpacing(10)
        self.review_tiles = []
        self.more = None
        review_layout.addLayout(self.review_items)
        self.review_empty = QLabel()
        self.review_empty.setObjectName("resultReviewEmpty")
        self.review_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.review_empty.setWordWrap(True)
        self.review_area.addWidget(self.review_section)
        self.review_area.addWidget(self.review_empty)
        layout.addWidget(self.review_area)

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
        self.retry = Button("Try again")
        self.retry.set_icon("rotate-ccw")
        buttons.addWidget(self.choose)
        buttons.addWidget(self.home)
        buttons.addStretch()
        buttons.addWidget(self.retry)
        layout.addLayout(buttons)
        self.details = ResultDetails(self)
        self.detail.clicked.connect(self.details.open_sheet)

    def display(self, routine, results, target_reps, history, clips=None):
        self.details.hide()
        self.details.set_results(results, routine.dtw_threshold, routine=routine,
                                 target_reps=target_reps,
                                 recorded_at=getattr(history, "session_recorded_at", None))
        self.score.set_score(history.average)
        self.score.set_results(results, routine.dtw_threshold)
        self.score.setAccessibleName(
            "Session score unavailable" if history.average is None
            else f"Session score: {history.average:g} out of 100"
        )
        self.comment.setText(encouragement(history.average, history.previous_best))
        self.history_warning.setVisible(not getattr(history, "available", True))
        self.chart.display(history)
        self._show_reps(results, routine.dtw_threshold, clips or {})

    def _show_reps(self, results, threshold, clips):
        while self.review_items.count():
            item = self.review_items.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.review_tiles = []
        self.more = None
        missed = [number for number, result in enumerate(results, 1)
                  if result.distance is not None and not result.matched(threshold)]
        height = (self.review_heading.sizeHint().height() + max(0, self.review_section.layout().spacing())
                  + 80 + 4 + self.fontMetrics().height())
        self.review_area.setFixedHeight(height)
        if missed:
            self.review_area.setCurrentWidget(self.review_section)
        else:
            all_matched = bool(results) and all(result.matched(threshold) for result in results)
            self.review_empty.setText("All reps matched!" if all_matched else
                                      "No above-limit reps. Some reps could not be evaluated." if results else
                                      "No reps were evaluated.")
            self.review_empty.setProperty("allMatched", all_matched)
            self.review_empty.style().unpolish(self.review_empty)
            self.review_empty.style().polish(self.review_empty)
            self.review_area.setCurrentWidget(self.review_empty)
        for number in missed:
            tile = QWidget()
            tile.setFixedWidth(80)
            tile_layout = QVBoxLayout(tile)
            tile_layout.setContentsMargins(0, 0, 0, 0)
            tile_layout.setSpacing(4)
            button = Button(rounded=False)
            button.setObjectName("reviewRepThumbnail")
            button.setFixedSize(80, 80)
            button.setAccessibleName(f"Review rep {number}")
            button.setToolTip(f"Review rep {number}")
            frames = clips.get(number) or []
            image = QImage.fromData(frames[len(frames) // 2][1]) if frames else QImage()
            if not image.isNull():
                button.setIcon(QIcon(square_thumbnail(image, 72)))
                button.setIconSize(QSize(72, 72))
            else:
                button.setText("—")
            button.clicked.connect(lambda checked=False, n=number: self.reviewRequested.emit(n))
            tile_layout.addWidget(button)
            label = QLabel(f"Rep #{number}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tile_layout.addWidget(label)
            tile.hide()
            self.review_items.addWidget(tile)
            self.review_tiles.append(tile)
        if missed:
            self.more = Button("Show more")
            self.more.clicked.connect(lambda: self.reviewRequested.emit(-1))
            self.more.hide()
            self.review_items.addWidget(self.more, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.review_items.addStretch()
        self._update_review_visibility()
        QTimer.singleShot(0, self._update_review_visibility)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "details"):
            self.details.setGeometry(self.rect())
        QTimer.singleShot(0, self._update_review_visibility)

    def _update_review_visibility(self):
        if not self.review_tiles or self.more is None:
            return
        width = self.review_section.width()
        spacing = self.review_items.spacing()
        count = len(self.review_tiles)
        if count * 80 + max(0, count - 1) * spacing <= width:
            visible = count
        else:
            available = max(0, width - self.more.sizeHint().width())
            visible = min(count, available // (80 + spacing))
        for index, tile in enumerate(self.review_tiles):
            tile.setVisible(index < visible)
        self.more.setVisible(visible < count)
