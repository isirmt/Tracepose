from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from models.app_state import AppState
from ui.routes import Page


class DoctorPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate
        layout = QHBoxLayout(self)
        actions = QVBoxLayout()
        register = QPushButton("Register a Routine")
        register.setMinimumHeight(64)
        register.clicked.connect(self.register)
        back = QPushButton("Back")
        back.clicked.connect(lambda: navigate(Page.HOME))
        actions.addStretch()
        actions.addWidget(register)
        actions.addStretch()
        actions.addWidget(back)
        layout.addLayout(actions, 2)
        column = QVBoxLayout()
        self.heading = QLabel()
        column.addWidget(self.heading)
        self.items = QListWidget()
        column.addWidget(self.items)
        if state.load_errors:
            warning = QLabel("Some routines could not be loaded.")
            warning.setToolTip("\n".join(state.load_errors))
            column.addWidget(warning)
        layout.addLayout(column, 3)
        state.routines_changed.connect(self.refresh)
        self.refresh()

    def register(self):
        self.state.begin_registration()
        self.navigate(Page.ROUTINE_NAME)

    def refresh(self):
        self.items.clear()
        self.heading.setText(f"Registered routines ({len(self.state.routines)})")
        for routine in self.state.routines:
            row = QWidget()
            layout = QHBoxLayout(row)
            name = QLabel(routine.name)
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setWordWrap(True)
            layout.addWidget(name, 1)
            remove = QPushButton("×")
            remove.setAccessibleName(f"Delete {routine.name}")
            remove.clicked.connect(lambda _, r=routine: self.remove(r))
            layout.addWidget(remove)
            item = QListWidgetItem(self.items)
            item.setSizeHint(row.sizeHint())
            self.items.setItemWidget(item, row)

    def remove(self, routine):
        answer = QMessageBox.question(self, "Delete routine", f"Delete {routine.name} and its video?")
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.state.delete_routine(routine.routine_id)
            except OSError as error:
                QMessageBox.warning(self, "Deletion error", str(error))


class RoutineNamePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate
        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(QLabel("Enter Routine Name"), alignment=Qt.AlignmentFlag.AlignCenter)
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. Knee Raise")
        self.name.setFixedWidth(360)
        layout.addWidget(self.name, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(QLabel("Recording starts automatically after Next."),
                         alignment=Qt.AlignmentFlag.AlignCenter)
        next_button = QPushButton("Next")
        next_button.setEnabled(False)
        self.name.textChanged.connect(lambda text: next_button.setEnabled(bool(text.strip())))
        self.name.returnPressed.connect(next_button.click)
        next_button.clicked.connect(self.confirm)
        layout.addWidget(next_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        back = QPushButton("Back")
        back.clicked.connect(self.cancel)
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)

    def showEvent(self, event):
        super().showEvent(event)
        self.name.setText(self.state.registration.name)
        self.name.setFocus()

    def cancel(self):
        self.state.begin_registration()
        self.navigate(Page.DOCTOR)

    def confirm(self):
        self.state.registration.name = self.name.text().strip()
        self.navigate(Page.REGISTER_CAMERA)
