import unittest

from PyQt6.QtWidgets import QApplication, QPushButton

from ui.routes import Page
from ui.sky_panel import SkyPanel, time_period
from views.home_page import HomePage


class HomeSkyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_sky_changes_with_greeting_period(self):
        sky = SkyPanel()
        for hour, period, symbol in ((5, "morning", "sun"), (11, "afternoon", "sun"),
                                     (18, "evening", "moon"), (4, "evening", "moon")):
            self.assertEqual(time_period(hour), period)
            sky.set_hour(hour)
            self.assertEqual(sky.period, period)
            self.assertEqual(sky.decorations[0][0], symbol)
            self.assertEqual([entry[0] for entry in sky.decorations[1:]], ["cloud"] * 3)
            self.assertTrue(all(renderer.isValid() for renderer in sky.renderers.values()))
        sky.close()

    def test_home_proportions_and_navigation(self):
        destinations = []
        page = HomePage(None, destinations.append)
        page.resize(1000, 700)
        page.show()
        self.app.processEvents()
        self.assertEqual((page.sky.width(), page.content.width()), (250, 750))
        next(button for button in page.findChildren(QPushButton) if button.text() == "Try a routine").click()
        next(button for button in page.findChildren(QPushButton) if button.text() == "for doctor").click()
        self.assertEqual(destinations, [Page.PATIENT, Page.DOCTOR])
        page.close()
