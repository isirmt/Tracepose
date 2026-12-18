"""A compact score with a color-coded progress ring."""

from decimal import Decimal, ROUND_HALF_UP

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget


class ScoreBadge(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.score = None
        self.setFixedSize(54, 54)

    def set_score(self, score):
        self.score = score
        self.setAccessibleName("No previous score" if score is None else f"Previous score: {score:g} out of 100")
        self.update()

    def text(self):
        if self.score is None:
            return ""
        return str(Decimal(str(self.score)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def score_color(self):
        if self.score < 30:
            return QColor("#dc5062")
        if self.score < 70:
            return QColor("#d99016")
        return QColor("#1f8070")

    def paintEvent(self, event):
        if self.score is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.score_color()
        circle = QRectF(4, 4, self.width() - 8, self.height() - 8)
        painter.setPen(QPen(QColor("#e2e8eb"), 4))
        painter.drawEllipse(circle)
        painter.setPen(QPen(color, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(circle, 90 * 16, -round(max(0, min(100, self.score)) / 100 * 360 * 16))
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(18)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
