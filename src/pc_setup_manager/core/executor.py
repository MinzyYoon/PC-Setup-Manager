"""실행기: 계획을 순서대로 실행한다. 한 작업이 실패해도 다음 작업을 계속한다."""
from __future__ import annotations

import threading
from collections import Counter
from typing import Callable

from .actions import ActionResult, Plan, PlanItem, Status

ProgressCallback = Callable[[int, int, PlanItem], None]


class Executor:
    def __init__(self, logger=None):
        self.logger = logger
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self, plan: Plan, on_progress: ProgressCallback | None = None) -> Counter:
        total = len(plan.items)
        summary: Counter = Counter()
        for i, item in enumerate(plan.items, start=1):
            if self._cancel.is_set():
                item.result = ActionResult(Status.CANCELLED, "사용자 취소")
            else:
                try:
                    item.result = item.action.apply()
                except Exception as e:  # 개별 실패는 전체를 멈추지 않는다
                    item.result = ActionResult(Status.FAILED, f"{type(e).__name__}: {e}")
            summary[item.result.status] += 1
            if self.logger:
                self.logger.action(item)
            if on_progress:
                on_progress(i, total, item)
        return summary
