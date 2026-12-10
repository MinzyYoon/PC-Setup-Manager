"""PC Setup Manager 자체를 생성된 00_PC_Setup 폴더에 보관한다.

- EXE로 실행 중: EXE 폴더(PC_Setup.exe, configs 등) → <연도>/00_PC_Setup/Release
- 휴대용 폴더로 실행 중: 폴더 전체(PC_Setup.exe, runtime, app) → <연도>/00_PC_Setup/Release/PC_Setup_Portable
- 소스로 실행 중: 저장소 폴더(.git 포함) → <연도>/00_PC_Setup/PC_Setup_Manager
- 현재 프로그램 목록과 폴더 구조 설정을 <연도>/00_PC_Setup/Configs에 날짜별 새 파일로 저장
- 이미 있는 파일은 내용과 상관없이 건너뛴다 (덮어쓰기·삭제 없음)
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

from . import catalog_store, layouts, paths
from .actions import Action, ActionResult, Check, CreateFile, Plan, Status
from .folder_manager import FolderTarget

EXCLUDE_DIRS = {"__pycache__", ".venv", "venv", "build", "dist", ".pytest_cache", ".mypy_cache", ".idea"}
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".tmp")


def app_source() -> tuple[Path, str]:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent, "exe"
    portable = paths.portable_root()
    if portable:
        return portable.resolve(), "portable"
    return paths._bundle_root().resolve(), "source"


def _iter_files(src: Path, skip: Path | None):
    for dirpath, dirnames, filenames in os.walk(src):
        d = Path(dirpath)
        dirnames[:] = [n for n in dirnames if n not in EXCLUDE_DIRS
                       and not (skip and (d / n).resolve() == skip)]
        for f in filenames:
            if not f.endswith(EXCLUDE_SUFFIX):
                yield d / f


class CopyTree(Action):
    """새 파일만 복사한다. 대상에 같은 이름이 있으면 건너뛴다."""
    category = "copy"

    def __init__(self, src: Path, dst: Path):
        self.src = Path(src).resolve()
        self.path = Path(dst)

    @property
    def id(self) -> str:
        return f"copy:{self.src}->{self.path}"

    def describe(self) -> str:
        return f"앱 보관: {self.src} → {self.path}"

    def _skip(self) -> Path | None:
        dst = self.path.resolve()
        try:
            dst.relative_to(self.src)  # 대상이 원본 안에 있으면 그 폴더는 복사하지 않음 (무한 복사 방지)
            return dst
        except ValueError:
            return None

    def _pairs(self):
        for f in _iter_files(self.src, self._skip()):
            yield f, self.path / f.relative_to(self.src)

    def check(self) -> tuple[Check, str]:
        if self.path.resolve() == self.src:
            return Check.DONE, "이미 보관 위치에서 실행 중"
        if self.path.exists() and not self.path.is_dir():
            return Check.CONFLICT, "같은 이름의 파일이 있음"
        total = missing = 0
        for _, d in self._pairs():
            total += 1
            missing += not d.exists()
        if missing == 0:
            return Check.DONE, f"파일 {total}개 모두 이미 있음"
        return Check.TODO, f"새 파일 {missing}개 복사 (이미 있는 {total - missing}개는 건너뜀)"

    def apply(self) -> ActionResult:
        state, msg = self.check()
        if state is Check.DONE:
            return ActionResult(Status.ALREADY_EXISTS, msg)
        if state is Check.CONFLICT:
            return ActionResult(Status.FAILED, msg)
        copied = skipped = 0
        for s, d in self._pairs():
            if d.exists():
                skipped += 1
                continue
            d.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(s, "rb") as fi, open(d, "xb") as fo:  # 'x' = 덮어쓰기 불가
                    while chunk := fi.read(1024 * 1024):
                        fo.write(chunk)
            except FileExistsError:
                skipped += 1
                continue
            copied += 1
        return ActionResult(Status.SUCCESS, f"{copied}개 복사, {skipped}개 건너뜀", details={"copied": copied})


def build_archive_plan(target: FolderTarget) -> Plan:
    src, kind = app_source()
    setup = target.year_root / "00_PC_Setup"
    dst = {"exe": setup / "Release", "portable": setup / "Release" / "PC_Setup_Portable"}.get(
        kind, setup / "PC_Setup_Manager")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    actions: list[Action] = [
        CopyTree(src, dst),
        CreateFile(setup / "Configs" / f"programs_{stamp}.json",
                   json.dumps(catalog_store.load_active_dict(), ensure_ascii=False, indent=2) + "\n"),
        CreateFile(setup / "Configs" / f"folder_layouts_{stamp}.json",
                   json.dumps(layouts.load_active_dict(), ensure_ascii=False, indent=2) + "\n"),
    ]
    kind_txt = {"exe": "실행 파일(EXE)", "portable": "휴대용 폴더 버전"}.get(kind, "소스 코드(Git 이력 포함)")
    plan = Plan(f"PC Setup Manager 보관 → {setup}",
                notes=[f"{kind_txt}을 복사합니다. 이미 있는 파일은 덮어쓰지 않습니다.",
                       "현재 프로그램 목록과 폴더 구조 설정을 Configs에 새 파일로 저장합니다."])
    plan.items = Plan.of("", actions).items
    return plan.refresh()
