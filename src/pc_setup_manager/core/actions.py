"""실행 계획(Plan)과 작업(Action).

시스템에 영향을 주는 모든 일은 Action으로 표현한다.
- describe(): 실행 계획 화면에 보여줄 문장
- check(): 실행 전에 상태 확인 (이미 있음 / 충돌 / 실행 필요)
- apply(): 실제 실행. 이 모듈에는 삭제나 덮어쓰기 코드가 없다.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class Status(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"              # 생성/설치 완료
    ALREADY_EXISTS = "ALREADY_EXISTS"  # 이미 있어서 건너뜀 (프로그램은 기존 설치됨)
    FAILED = "FAILED"
    MANUAL_REQUIRED = "MANUAL_REQUIRED"
    NEEDS_SETUP = "NEEDS_SETUP"
    CANCELLED = "CANCELLED"


STATUS_LABEL = {
    Status.PENDING: "대기",
    Status.SUCCESS: "성공",
    Status.ALREADY_EXISTS: "건너뜀(이미 있음)",
    Status.FAILED: "실패",
    Status.MANUAL_REQUIRED: "수동 설치 필요",
    Status.NEEDS_SETUP: "추가 설정 필요",
    Status.CANCELLED: "취소됨",
}


class Check(str, Enum):
    TODO = "TODO"          # 실행하면 변경됨
    DONE = "DONE"          # 이미 되어 있음 → 건너뜀
    CONFLICT = "CONFLICT"  # 같은 이름의 다른 종류가 있음 → 실행하지 않음


@dataclass
class ActionResult:
    status: Status
    message: str = ""
    needs_reboot: bool = False
    details: dict = field(default_factory=dict)  # 버전, 경로, 공식 URL, 설치 후 체크리스트 등


class Action(ABC):
    category = "generic"

    @property
    @abstractmethod
    def id(self) -> str: ...

    @abstractmethod
    def describe(self) -> str: ...

    @abstractmethod
    def check(self) -> tuple[Check, str]: ...

    @abstractmethod
    def apply(self) -> ActionResult: ...


class CreateFolder(Action):
    category = "folder"

    def __init__(self, path: Path):
        self.path = Path(path)

    @property
    def id(self) -> str:
        return f"folder:{self.path}"

    def describe(self) -> str:
        return f"폴더 생성: {self.path}"

    def check(self) -> tuple[Check, str]:
        if self.path.is_dir():
            return Check.DONE, "이미 있음"
        if self.path.exists():
            return Check.CONFLICT, "같은 이름의 파일이 있음"
        return Check.TODO, "새로 생성"

    def apply(self) -> ActionResult:
        state, msg = self.check()
        if state is Check.DONE:
            return ActionResult(Status.ALREADY_EXISTS, msg)
        if state is Check.CONFLICT:
            return ActionResult(Status.FAILED, msg)
        # 부모까지 만들되, 마지막 폴더는 exist_ok=False로 경쟁 상황도 감지
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.mkdir(exist_ok=False)
        return ActionResult(Status.SUCCESS, "생성됨")


class CreateFile(Action):
    """새 파일만 만든다. 이미 있으면 내용과 상관없이 건너뛴다."""
    category = "file"

    def __init__(self, path: Path, content: str):
        self.path = Path(path)
        self.content = content

    @property
    def id(self) -> str:
        return f"file:{self.path}"

    def describe(self) -> str:
        return f"파일 생성: {self.path}"

    def check(self) -> tuple[Check, str]:
        if self.path.is_file():
            return Check.DONE, "이미 있음 (덮어쓰지 않음)"
        if self.path.exists():
            return Check.CONFLICT, "같은 이름의 폴더가 있음"
        return Check.TODO, "새로 생성"

    def apply(self) -> ActionResult:
        state, msg = self.check()
        if state is Check.DONE:
            return ActionResult(Status.ALREADY_EXISTS, msg)
        if state is Check.CONFLICT:
            return ActionResult(Status.FAILED, msg)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            # 'x' 모드: 파일이 생긴 순간이라도 이미 있으면 FileExistsError → 덮어쓰기 불가
            with open(self.path, "x", encoding="utf-8", newline=os.linesep if os.name == "nt" else "\n") as f:
                f.write(self.content)
        except FileExistsError:
            return ActionResult(Status.ALREADY_EXISTS, "이미 있음 (덮어쓰지 않음)")
        return ActionResult(Status.SUCCESS, "생성됨")


@dataclass
class PlanItem:
    action: Action
    check: Check = Check.TODO
    check_message: str = ""
    result: ActionResult | None = None


@dataclass
class Plan:
    title: str
    items: list[PlanItem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # 계획 화면에 표시할 참고 사항
    meta: dict = field(default_factory=dict)        # 예: library_target, library_reused

    @classmethod
    def of(cls, title: str, actions: list[Action]) -> "Plan":
        return cls(title, [PlanItem(a) for a in actions])

    def refresh(self) -> "Plan":
        for item in self.items:
            try:
                item.check, item.check_message = item.action.check()
            except OSError as e:
                item.check, item.check_message = Check.CONFLICT, f"확인 실패: {e}"
        return self

    def count(self, state: Check) -> int:
        return sum(1 for i in self.items if i.check is state)
