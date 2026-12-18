"""Nested wall-clock measurements, isolated per worker."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
import json
import logging
import os
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

_current = ContextVar("timing", default=None)


def _save(report):
    directory = Path(os.getenv("SIIT_TIMING_DIR", "timings"))
    try:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        path = directory / f"{stamp}_{report['operation']}_{uuid4().hex}.json"
        data = json.dumps(report, indent=2, allow_nan=False)
        with path.open("x", encoding="utf-8") as output:
            output.write(data)
    except (OSError, TypeError, ValueError):
        logging.exception("Cannot save processing times")


def parameters(**values):
    report = _current.get()
    if report is not None:
        report.parameters.update(values)


@contextmanager
def stage(name, report=None):
    if report is None:
        report = _current.get()
    if report is None:
        yield
        return
    stats = report.stages.setdefault(name, {"calls": 0, "total_ms": 0.0})
    start = perf_counter_ns()
    try:
        yield
    finally:
        stats["total_ms"] += (perf_counter_ns() - start) / 1e6
        stats["calls"] += 1


class Measurement:
    """Explicit lifetime for Qt callbacks, or use measured for a single call."""

    def __init__(self, name, **values):
        self.parameters = values
        self.stages = {}
        self.children = []
        self.report = dict(operation=name, started_utc=datetime.now(timezone.utc).isoformat(),
                           parameters=values, stages=self.stages, children=self.children)
        self.start = perf_counter_ns()

    def finish(self, status="ok", parent=None):
        self.report.update(status=status, elapsed_ms=(perf_counter_ns() - self.start) / 1e6)
        if parent is None:
            _save(self.report)
        else:
            parent.children.append(self.report)


def measured(name):
    def decorate(function):
        @wraps(function)
        def run(*args, **kwargs):
            report = Measurement(name)
            token = _current.set(report)
            status = "ok"
            try:
                return function(*args, **kwargs)
            except BaseException as error:
                status = type(error).__name__
                raise
            finally:
                _current.reset(token)
                report.finish(status, _current.get())
        return run
    return decorate
