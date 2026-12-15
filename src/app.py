"""PyQt multi screen"""

import sys

from PyQt6.QtWidgets import QApplication

from models.app_state import AppState
from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Workshop group1 demo app")

    # single state
    state = AppState()
    window = MainWindow(state)
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
