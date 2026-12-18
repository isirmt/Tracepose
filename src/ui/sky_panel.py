"""Decorative sky whose colors and icons follow the time of day."""

import random
from pathlib import Path

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QSizePolicy, QWidget


SKIES = {
    "morning": ("#d9eef8", "sun", "#b65f00", "#ffffff"),
    "afternoon": ("#9fd4ec", "sun", "#ad5800", "#ffffff"),
    "evening": ("#33476f", "moon", "#fff0c2", "#c7d5e6"),
}


def time_period(hour):
    return "morning" if 5 <= hour < 11 else "afternoon" if 11 <= hour < 18 else "evening"


class SkyPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.period = "morning"
        self.decorations = []
        self.renderers = {}

    def set_hour(self, hour):
        self.period = time_period(hour)
        _, star, star_color, cloud_color = SKIES[self.period]
        folder = Path(__file__).resolve().parent.parent / "assets" / "icons"
        for renderer in self.renderers.values():
            renderer.deleteLater()
        self.renderers = {}
        for name, color in ((star, star_color), ("cloud", cloud_color)):
            svg = (folder / f"{name}.svg").read_bytes().replace(b"currentColor", color.encode("ascii"))
            self.renderers[name] = QSvgRenderer(QByteArray(svg), self)
        self.decorations = [(star, random.uniform(.12, .48), random.uniform(.06, .16), random.uniform(.30, .42))]
        for top in (.29, .50, .72):
            size = random.uniform(.17, .27)
            self.decorations.append(("cloud", random.uniform(.05, 1 - size - .05),
                                     random.uniform(top, top + .08), size))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(SKIES[self.period][0]))
        for name, x, y, size in self.decorations:
            side = min(self.width() * size, self.height() * .16)
            self.renderers[name].render(painter, QRectF(x * self.width(), y * self.height(), side, side))
