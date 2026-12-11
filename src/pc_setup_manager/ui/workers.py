"""백그라운드 작업 (GUI가 멈추지 않도록 QThreadPool에서 실행)."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from ..core.actions import Plan
from ..core.config import Program
from ..core.detection import Detector
from ..core.executor import Executor


class DetectSignals(QObject):
    one = Signal(str, object)   # program key, Detection
    listed = Signal(object)     # winget list 결과 (list[ListedPackage] | None) — 최신 여부 확인용
    done = Signal()


class DetectWorker(QRunnable):
    def __init__(self, programs: list[Program], detector: Detector | None = None, client=None):
        super().__init__()
        self.programs = programs
        self.detector = detector or Detector()
        self.client = client
        self.signals = DetectSignals()

    def run(self) -> None:
        for p in self.programs:
            self.signals.one.emit(p.key, self.detector.detect(p))
        try:
            from ..core.winget import WingetClient
            listed = (self.client or WingetClient()).list_installed()
        except Exception:  # noqa: BLE001 - 최신 여부 확인 실패는 검사 전체를 막지 않음
            listed = None
        self.signals.listed.emit(listed)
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


class EnvSignals(QObject):
    done = Signal(object)  # EnvInfo


class EnvWorker(QRunnable):
    """winget 버전, 관리자 그룹 여부 확인 (읽기 전용)."""

    def __init__(self):
        super().__init__()
        self.signals = EnvSignals()

    def run(self) -> None:
        from ..core.installer import probe_environment
        from ..core.winget import WingetClient
        self.signals.done.emit(probe_environment(WingetClient()))


class FeedSignals(QObject):
    done = Signal(object, str)  # AiCatalog | None, 오류 메시지


class AiFeedWorker(QRunnable):
    """AI 도구 온라인 목록 내려받기 (실패해도 기존 목록 유지)."""

    def __init__(self, url: str):
        super().__init__()
        self.url = url
        self.signals = FeedSignals()

    def run(self) -> None:
        from ..core import ai_tools
        try:
            self.signals.done.emit(ai_tools.fetch(self.url), "")
        except Exception as e:  # noqa: BLE001
            self.signals.done.emit(None, str(e))


class UpdateCheckWorker(QRunnable):
    """GitHub에 새 버전이 있는지 확인 (실패해도 조용히 넘어감)."""

    def __init__(self):
        super().__init__()
        self.signals = FeedSignals()

    def run(self) -> None:
        from ..core import updater
        try:
            self.signals.done.emit(updater.check(), "")
        except Exception as e:  # noqa: BLE001
            self.signals.done.emit(None, str(e))


class ProgressBridge(QObject):
    """설치 스레드의 winget 진행률(%)을 화면으로 넘긴다."""
    progress = Signal(object)  # int 0~100 또는 None
