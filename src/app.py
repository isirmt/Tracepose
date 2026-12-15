"""PyQt multi screen"""

import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from models.app_state import AppState
from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Workshop group1 demo app")

    # single state
    state = AppState()
    window = MainWindow(state)
    stylesheet = Path(__file__).parent / "ui" / "styles.qss"
    for page in window.pages.values():
        if page.objectName() == "styledPage":
            page.setStyleSheet(stylesheet.read_text(encoding="utf-8"))
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
