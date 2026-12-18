import unittest

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QWidget

from ui.theme import apply_light_theme


class LightThemeTests(unittest.TestCase):
    def test_light_colors_replace_dark_system_palette(self):
        app = QApplication.instance() or QApplication([])
        previous_palette = app.palette()
        previous_style = app.style().objectName()
        previous_scheme = app.styleHints().colorScheme()
        try:
            dark = QPalette()
            dark.setColor(QPalette.ColorRole.Window, QColor("#111111"))
            dark.setColor(QPalette.ColorRole.Base, QColor("#222222"))
            dark.setColor(QPalette.ColorRole.WindowText, QColor("#eeeeee"))
            app.setPalette(dark)
            apply_light_theme(app)
            self.assertEqual(QWidget().palette().color(QPalette.ColorRole.Window).name(), "#f0f0f0")
            self.assertEqual(QLineEdit().palette().color(QPalette.ColorRole.Base).name(), "#ffffff")
            self.assertEqual(QLabel().palette().color(QPalette.ColorRole.WindowText).name(), "#333333")
            self.assertEqual(app.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text).name(), "#8997a0")
        finally:
            app.styleHints().setColorScheme(previous_scheme)
            app.setStyle(previous_style)
            app.setPalette(previous_palette)
