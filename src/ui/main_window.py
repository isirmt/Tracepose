from PyQt6.QtWidgets import QMainWindow, QStackedWidget

from models.app_state import AppState
from ui.routes import Page
from views.home_page import HomePage
from views.doctor_page import DoctorPage, RoutineNamePage
from views.clipping_page import ClippingPage
from views.patient_page import PatientPage
from views.register_camera_page import RegisterCameraPage
from views.reps_page import RepsPage


class MainWindow(QMainWindow):
    """main window that manages multiple pages"""

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.setWindowTitle("Tracepose")
        self.resize(800, 600)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.pages = {
            Page.HOME: HomePage(state, self.navigate),
            Page.PATIENT: PatientPage(state, self.navigate),
            Page.DOCTOR: DoctorPage(state, self.navigate),
            Page.ROUTINE_NAME: RoutineNamePage(state, self.navigate),
            Page.CLIPPING: ClippingPage(state, self.navigate),
            Page.REGISTER_CAMERA: RegisterCameraPage(state, self.navigate),
            Page.REPS: RepsPage(state, self.navigate),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        self.navigate(Page.HOME)

    def navigate(self, page: Page) -> None:
        previous = self.stack.currentWidget()
        self.stack.setCurrentWidget(self.pages[page])
        if previous == self.pages[Page.CLIPPING] or (
            previous == self.pages[Page.REGISTER_CAMERA] and page != Page.CLIPPING
        ):
            self.pages[Page.REGISTER_CAMERA].clear_recording()

    def closeEvent(self, event):
        if self.pages[Page.CLIPPING].output or self.pages[Page.CLIPPING].saving:
            event.ignore()
            return
        super().closeEvent(event)
