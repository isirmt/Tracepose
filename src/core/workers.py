"""Run slow core calls in a background thread so a page does not freeze.

Example (inside a page):

    from core.service import evaluate_recording
    from core.workers import TaskThread

    self.task = TaskThread(evaluate_recording, store, routine_id, video_path)
    self.task.succeeded.connect(self.show_result)    # receives the Evaluation
    self.task.failed.connect(self.show_error)        # receives a readable message
    self.task.start()                                 # keep a reference to self.task!
"""
from PyQt6.QtCore import QThread, pyqtSignal


class TaskThread(QThread):
    succeeded = pyqtSignal(object)   # the function's return value
    failed = pyqtSignal(str)         # error message

    def __init__(self, fn, *args, parent=None, **kwargs) -> None:
        super().__init__(parent)
        self._fn, self._args, self._kwargs = fn, args, kwargs

    def run(self) -> None:
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as e:  # report every error to the page instead of crashing the app
            self.failed.emit(str(e))
        else:
            self.succeeded.emit(result)
