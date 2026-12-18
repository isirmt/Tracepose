"""A compact score with a color-coded progress ring."""

from decimal import Decimal, ROUND_HALF_UP

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget


class ScoreBadge(QWidget):
    def __init__(self, parent=None, *, size=54):
        super().__init__(parent)
        self.score = None
        self.results = None
        self.threshold = 0
        self.setFixedSize(size, size)

    def set_score(self, score):
        self.score = score
        self.setAccessibleName("No previous score" if score is None else f"Previous score: {score:g} out of 100")
        self.update()

    def text(self):
        if self.score is None:
            return "—"
        return str(Decimal(str(self.score)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def score_color(self):
        if self.score is None:
            return QColor("#8997a0")
        if self.score < 30:
            return QColor("#dc5062")
        if self.score < 70:
            return QColor("#d99016")
        return QColor("#1f8070")

    def set_results(self, results, threshold):
        self.results = list(results)
        self.threshold = threshold
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.score_color()
        thickness = max(4, self.width() * .065)
        inset = thickness / 2 + 2
        circle = QRectF(inset, inset, self.width() - 2 * inset, self.height() - 2 * inset)
        painter.setPen(QPen(QColor("#e2e8eb"), thickness))
        painter.drawEllipse(circle)
        if self.score is not None and self.score > 0:
            painter.setPen(QPen(color, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(circle, 90 * 16, -round(max(0, min(100, self.score)) / 100 * 360 * 16))
        if self.results:
            inner_inset = inset + thickness * 1.5
            inner = QRectF(inner_inset, inner_inset, self.width() - 2 * inner_inset, self.height() - 2 * inner_inset)
            segment = 360 / len(self.results)
            gap = min(3, segment * .15) if len(self.results) > 1 else 0
            for index, result in enumerate(self.results):
                shade = "#8997a0" if result.distance is None else (
                    "#16866a" if result.matched(self.threshold) else "#b45309")
                painter.setPen(QPen(QColor(shade), max(2, thickness * .4), Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                painter.drawArc(inner, round((90 - index * segment - gap / 2) * 16), -round((segment - gap) * 16))
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(round(self.width() * .24) if self.results is not None else 18)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
