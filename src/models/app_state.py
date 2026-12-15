"""shared state management for multi screen app"""

from PyQt6.QtCore import QObject, pyqtSignal


class AppState(QObject):
    """state management for multi screen app"""

    # user_name_changed = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        # self._user_name = "guest"

    # @property
    # def user_name(self) -> str:
        # return self._user_name

    # def set_user_name(self, name: str) -> None:
        # name = name.strip() or "guest"
        # if name != self._user_name:
            # self._user_name = name
            # self.user_name_changed.emit(name)