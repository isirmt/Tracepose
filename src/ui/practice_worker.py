"""One reference and a FIFO of completed movements per practice session."""

import logging
from queue import Queue

from PyQt6.QtCore import QThread, pyqtSignal

from core.practice import Assessment, assess, prepare_reference
from core.motion_tracker import MotionReference


class PracticeWorker(QThread):
    ready = pyqtSignal()
    failed = pyqtSignal(str)
    scored = pyqtSignal(int, object)

    def __init__(self, routine, parent):
        super().__init__(parent)
        self.routine = routine
        self.motion = None
        self._jobs = Queue()

    def submit(self, number, sequence):
        self._jobs.put((number, sequence))

    def run(self):
        try:
            reference = prepare_reference(self.routine, self.isInterruptionRequested)
        except InterruptedError:
            return
        except Exception as error:
            self.failed.emit(str(error))
            return
        if isinstance(reference, MotionReference):
            self.motion = reference
        self.ready.emit()
        while not self.isInterruptionRequested():
            job = self._jobs.get()
            if job is None:
                break
            number, sequence = job
            try:
                result = assess(reference, sequence)
            except Exception:
                logging.exception("Could not evaluate repetition %d", number)
                result = Assessment(None, "Comparison failed")
            self.scored.emit(number, result)

    def shutdown(self):
        self.requestInterruption()
        self._jobs.put(None)
        self.wait()
        self.deleteLater()
