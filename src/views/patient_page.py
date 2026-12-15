"""Patient 画面。"""

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from models.app_state import AppState
from ui.routes import Page


class PatientPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        back_button = QPushButton("Back")
        back_button.clicked.connect(lambda: navigate(Page.HOME))

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Select a Routine"))
        self.items = QListWidget()
        layout.addWidget(self.items)
        state.routines_changed.connect(self.refresh)
        self.refresh()
        layout.addWidget(back_button)

    def refresh(self):
        self.items.clear()
        for routine in self.state.routines:
            item = QListWidgetItem(routine.name, self.items)
            item.setData(Qt.ItemDataRole.UserRole, routine.routine_id)
