import unittest

from PyQt6.QtCore import QByteArray
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication

from ui.line_chart import LineChart


class LineChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_svg_handles_empty_single_and_scrolled_series(self):
        chart = LineChart(title="Score & progress", window=3)
        chart.resize(400, 180)
        self.assertTrue(QSvgRenderer(QByteArray(chart.svg().encode())).isValid())
        self.assertIn("No data yet", chart.svg())
        chart.set_values([50])
        self.assertEqual(chart.svg().count("<circle "), 1)
        chart.set_values([10, 20, 30, 40])
        self.assertEqual(chart.scroll.value(), 1)
        self.assertEqual(chart.svg().count("<circle "), 3)
        self.assertIn('fill="url(#fill)"', chart.svg())
        self.assertTrue(QSvgRenderer(QByteArray(chart.svg().encode())).isValid())
        chart.show()
        self.app.processEvents()
        self.assertFalse(chart.grab().isNull())
        chart.close()

    def test_background_can_be_custom_or_transparent(self):
        custom = LineChart(background="#f0f8f4")
        transparent = LineChart(background=None)
        self.assertIn('fill="#f0f8f4"', custom.svg())
        self.assertNotIn('<rect ', transparent.svg())
        self.assertTrue(QSvgRenderer(QByteArray(transparent.svg().encode())).isValid())

    def test_axis_labels_can_be_hidden_independently(self):
        chart = LineChart(show_x_labels=False, show_y_labels=True)
        chart.resize(400, 180)
        chart.set_values([10, 20, 30])
        self.assertIn('>100</text>', chart.svg())
        self.assertNotIn('>3</text>', chart.svg())
        chart.show_x_labels, chart.show_y_labels = True, False
        self.assertNotIn('>100</text>', chart.svg())
        self.assertIn('>3</text>', chart.svg())

    def test_grid_can_be_hidden(self):
        chart = LineChart(show_grid=False)
        chart.set_values([20, 50])
        self.assertNotIn('stroke="#e5eeec"', chart.svg())
        chart.show_grid = True
        self.assertEqual(chart.svg().count('stroke="#e5eeec"'), 6)

    def test_points_can_be_hidden_except_for_a_single_value(self):
        chart = LineChart(show_multiple_points=False)
        chart.set_values([40])
        self.assertEqual(chart.svg().count("<circle "), 1)
        chart.set_values([40, 60])
        self.assertNotIn("<circle ", chart.svg())
        self.assertIn('stroke="#1f8070"', chart.svg())
        chart.show_last_point = True
        self.assertEqual(chart.svg().count("<circle "), 1)
