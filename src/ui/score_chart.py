from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QScrollBar, QWidget


class ScoreChart(QWidget):
    window = 30

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(155)
        self.history = None
        self.scroll = QScrollBar(Qt.Orientation.Horizontal, self)
        self.scroll.valueChanged.connect(self.update)

    def resizeEvent(self, event):
        self.scroll.setGeometry(36, self.height() - 16, self.width() - 56, 16)

    def display(self, history):
        self.history = history
        self.scroll.setRange(0, max(0, len(history.scores) - self.window))
        self.scroll.setPageStep(self.window)
        self.scroll.setValue(self.scroll.maximum())
        self.scroll.setVisible(self.scroll.maximum() > 0)
        self.update()

    def paintEvent(self, event):
        if self.history is None:
            return
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f7fafc"))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        start = self.scroll.value()
        scores = self.history.scores[start:start + self.window]
        ink = QColor("#30465c")
        painter.setPen(ink)
        painter.drawText(10, 17, "Average score by session  ·  Gray = earlier sessions  ·  Teal = this session")
        if not scores:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No scored sessions yet")
            return
        bottom = self.height() - 40
        scale = (bottom - 34) / 100
        for value in (0, 20, 40, 60, 80, 100):
            y = round(bottom - scale * value)
            painter.setPen(ink)
            painter.drawText(6, y + 5, str(value))
            painter.setPen(QColor("#d8e2eb"))
            painter.drawLine(38, y, self.width() - 20, y)
        step = max(1, self.width() - 68) / max(1, len(scores) - 1)
        previous = None
        for i, score in enumerate(scores):
            x = self.width() / 2 if len(scores) == 1 else 44 + i * step
            if i % max(1, round(48 / step)) == 0:
                painter.setPen(ink)
                painter.drawText(round(x) - 6, bottom + 18, str(start + i + 1))
            point = QPointF(x, bottom - scale * score)
            color = QColor("#78899c" if start + i < self.history.start else "#00796b")
            painter.setPen(QPen(color, 2))
            if previous is not None:
                painter.drawLine(previous, point)
            painter.setBrush(color)
            painter.drawEllipse(point, 3, 3)
            previous = point
