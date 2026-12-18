"""Reusable SVG line chart with a scrollable series and gradient fill."""

from html import escape
from math import isfinite

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QScrollBar, QWidget


class LineChart(QWidget):
    def __init__(self, parent=None, *, title="", color="#1f8070", background="#ffffff", minimum=0,
                 maximum=100, window=30, empty_text="No data yet",
                 show_x_labels=True, show_y_labels=True, show_grid=True,
                 show_fill=True, compact=False, show_multiple_points=True, show_last_point=False):
        super().__init__(parent)
        if maximum <= minimum or window < 1:
            raise ValueError("Invalid chart range or window size")
        self.title, self.color, self.background = title, color, background
        self.minimum, self.maximum, self.window = minimum, maximum, window
        self.empty_text = empty_text
        self.show_x_labels, self.show_y_labels = show_x_labels, show_y_labels
        self.show_grid = show_grid
        self.show_fill, self.compact = show_fill, compact
        self.show_multiple_points = show_multiple_points
        self.show_last_point = show_last_point
        self.values = []
        self.setMinimumHeight(20 if compact else 155)
        self.scroll = QScrollBar(Qt.Orientation.Horizontal, self)
        self.scroll.valueChanged.connect(self.update)
        self.scroll.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scroll.setGeometry(38, self.height() - 16, max(0, self.width() - 58), 16)

    def set_values(self, values):
        values = [float(value) for value in values]
        if not all(isfinite(value) for value in values):
            raise ValueError("Chart values must be finite")
        self.values = values
        self.scroll.setRange(0, max(0, len(values) - self.window))
        self.scroll.setPageStep(self.window)
        self.scroll.setValue(self.scroll.maximum())
        self.scroll.setVisible(self.scroll.maximum() > 0)
        self.update()

    def svg(self):
        width = max(20 if self.compact else 80, self.width())
        height = max(20 if self.compact else 100, self.height())
        left = 6 if self.compact else 44
        right = max(left + 1, width - (6 if self.compact else 20))
        top = 6 if self.compact else 34
        bottom = max(top + 1, height - (6 if self.compact else (40 if self.scroll.maximum() else 24)))
        title, color = escape(self.title), escape(self.color, quote=True)
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                 f'viewBox="0 0 {width} {height}" font-family="Arial">',
                 '<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">'
                 f'<stop offset="0" stop-color="{color}" stop-opacity="0.32"/>'
                 f'<stop offset="1" stop-color="{color}" stop-opacity="0"/>'
                 '</linearGradient></defs>',
                 ]
        if self.background is not None:
            background = escape(self.background, quote=True)
            parts.append(f'<rect width="{width}" height="{height}" rx="10" fill="{background}"/>')
        if title:
            parts.append(f'<text x="12" y="19" fill="#30465c" font-size="13">{title}</text>')
        start = self.scroll.value()
        values = self.values[start:start + self.window]
        if not values:
            if self.empty_text:
                parts.append(f'<text x="{width / 2}" y="{height / 2}" text-anchor="middle" '
                             f'fill="#64748b" font-size="13">{escape(self.empty_text)}</text>')
            parts.append('</svg>')
            return "".join(parts)
        for i in range(6):
            value = self.minimum + (self.maximum - self.minimum) * i / 5
            y = bottom - (bottom - top) * i / 5
            if self.show_grid:
                parts.append(f'<path d="M {left} {y:.2f} H {right}" stroke="#e5eeec"/>')
            if self.show_y_labels:
                parts.append(f'<text x="{left - 7}" y="{y + 4:.2f}" text-anchor="end" '
                             f'fill="#64748b" font-size="11">{value:g}</text>')
        step = (right - left) / max(1, len(values) - 1)
        points = []
        for i, value in enumerate(values):
            x = (left + right) / 2 if len(values) == 1 else left + i * step
            fraction = max(0, min(1, (value - self.minimum) / (self.maximum - self.minimum)))
            y = bottom - fraction * (bottom - top)
            points.append((x, y))
            if self.show_x_labels and i % max(1, round(48 / max(step, 1))) == 0:
                parts.append(f'<text x="{x:.2f}" y="{bottom + 17}" text-anchor="middle" '
                             f'fill="#64748b" font-size="11">{start + i + 1}</text>')
        line = " ".join(f'{"M" if i == 0 else "L"} {x:.2f} {y:.2f}'
                        for i, (x, y) in enumerate(points))
        if len(points) > 1:
            if self.show_fill:
                parts.append(f'<path d="{line} L {points[-1][0]:.2f} {bottom} '
                             f'L {points[0][0]:.2f} {bottom} Z" fill="url(#fill)"/>')
            parts.append(f'<path d="{line}" fill="none" stroke="{color}" stroke-width="2.5" '
                         'stroke-linecap="round" stroke-linejoin="round"/>')
        visible_points = points if self.show_multiple_points else (
            points[-1:] if len(points) == 1 or self.show_last_point else []
        )
        for x, y in visible_points:
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" '
                         f'fill="{color}" stroke="white" stroke-width="1.5"/>')
        parts.append('</svg>')
        return "".join(parts)

    def paintEvent(self, event):
        painter = QPainter(self)
        renderer = QSvgRenderer(QByteArray(self.svg().encode("utf-8")))
        renderer.render(painter)
