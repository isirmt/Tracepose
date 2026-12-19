"""PyQt multi screen"""

import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon

from models.app_state import AppState
from ui.main_window import MainWindow
from ui.theme import apply_light_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Tracepose")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "favicon.ico")))
    apply_light_theme(app)
    stylesheet = Path(__file__).parent / "ui" / "styles.qss"
    app.setStyleSheet(stylesheet.read_text(encoding="utf-8"))

    # single state
    state = AppState()
    window = MainWindow(state)
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
