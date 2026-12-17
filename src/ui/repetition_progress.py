"""Circular progress with one segment per repetition."""

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ui.button import Button

PROGRESS_COLORS = {
    "not_started": "#e2e8eb",
    "comparing": "#73a9c1",
    "not_evaluated": "#8997a0",
    "matched": "#16866a",
    "above_limit": "#b45309",
}


class RepetitionProgress(QWidget):
    increase_requested = pyqtSignal()
    decrease_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._target = 1
        self._completed = 0
        self._assessments = {}
        self._threshold = 0.0
        self.setMinimumSize(120, 120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.increase = Button(parent=self, rounded=False)
        self.decrease = Button(parent=self, rounded=False)
        for button, icon, name in ((self.increase, "chevron-up", "Increase target repetitions"),
                                   (self.decrease, "chevron-down", "Decrease target repetitions")):
            button.setObjectName("targetArrow")
            button.setFixedSize(28, 24)
            button.set_icon(icon, 24)
            button.setAccessibleName(name)
            button.setToolTip(name)
        self.increase.clicked.connect(self.increase_requested.emit)
        self.decrease.clicked.connect(self.decrease_requested.emit)
        self._update_accessibility()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        center_x, center_y = self.width() // 2, self.height() // 2
        self.increase.move(center_x - 14, center_y - 46)
        self.decrease.move(center_x - 14, center_y + 22)

    def setRange(self, minimum, maximum):
        self._target = max(1, maximum)
        self._completed = min(self._completed, self._target)
        self._update_accessibility()
        self.update()

    def maximum(self):
        return self._target

    def setValue(self, value):
        self._completed = max(0, min(value, self._target))
        self._update_accessibility()
        self.update()

    def value(self):
        return self._completed

    def text(self):
        return f"{self._completed} / {self._target}"

    def set_assessments(self, assessments, threshold):
        self._assessments = dict(assessments)
        self._threshold = threshold
        self._update_accessibility()
        self.update()

    def _update_accessibility(self):
        self.setAccessibleName(f"Completed repetitions: {self.text()}")
        self.setAccessibleDescription(
            "Green: matched; amber: above limit; blue: awaiting comparison; gray: not evaluated."
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 16
        thickness = max(8.0, min(18.0, side * 0.09))
        diameter = max(1.0, side - thickness)
        circle = QRectF((self.width() - diameter) / 2, (self.height() - diameter) / 2, diameter, diameter)
        segment = 360.0 / self._target
        gap = min(3.0, segment * 0.18) if self._target > 1 else 0
        for index in range(self._target):
            result = self._assessments.get(index + 1)
            if index >= self._completed:
                color = PROGRESS_COLORS["not_started"]
            elif result is None:
                color = PROGRESS_COLORS["comparing"]
            elif result.distance is None:
                color = PROGRESS_COLORS["not_evaluated"]
            elif result.matched(self._threshold):
                color = PROGRESS_COLORS["matched"]
            else:
                color = PROGRESS_COLORS["above_limit"]
            painter.setPen(QPen(QColor(color), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            start = 90.0 - index * segment - gap / 2
            painter.drawArc(circle, round(start * 16), -round((segment - gap) * 16))
        painter.setPen(QColor("#273849"))
        font = QFont(self.font())
        font.setBold(True)
        font.setPointSizeF(max(12.0, min(26.0, side * 0.11)))
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
