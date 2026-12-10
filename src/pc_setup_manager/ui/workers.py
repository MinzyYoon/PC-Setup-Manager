"""백그라운드 작업 (GUI가 멈추지 않도록 QThreadPool에서 실행)."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from ..core.actions import Plan
from ..core.config import Program
from ..core.detection import Detector
from ..core.executor import Executor


class DetectSignals(QObject):
    one = Signal(str, object)   # program key, Detection
    done = Signal()


class DetectWorker(QRunnable):
    def __init__(self, programs: list[Program], detector: Detector | None = None):
        super().__init__()
        self.programs = programs
        self.detector = detector or Detector()
        self.signals = DetectSignals()

    def run(self) -> None:
        for p in self.programs:
            self.signals.one.emit(p.key, self.detector.detect(p))
        self.signals.done.emit()


class ExecSignals(QObject):
    progress = Signal(int, int, object)  # i, total, PlanItem
    done = Signal(object)                # Counter


class ExecWorker(QRunnable):
    def __init__(self, plan: Plan, executor: Executor):
        super().__init__()
        self.plan = plan
        self.executor = executor
        self.signals = ExecSignals()

    def run(self) -> None:
        summary = self.executor.run(self.plan, lambda i, t, item: self.signals.progress.emit(i, t, item))
        self.signals.done.emit(summary)
