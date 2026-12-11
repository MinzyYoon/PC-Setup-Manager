"""관리자 권한으로 다시 실행 (Windows 표준 UAC 확인 창 사용, 우회 없음).

앱을 관리자 권한으로 한 번 실행하면 그 안에서 실행하는 winget 설치들은 프로그램마다 권한 창을 띄우지 않는다.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import paths

IS_WINDOWS = os.name == "nt"
RESUME_ARG = "--resume-selection"


def is_elevated() -> bool | None:
    if not IS_WINDOWS:
        return None
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return None


def relaunch_command() -> tuple[str, list[str]]:
    """(실행 파일, 인자) — 휴대용 버전은 PC_Setup.exe, 단일 EXE는 자기 자신, 개발 환경은 python -m."""
    root = paths.portable_root()
    if root is not None:
        return str(root / "PC_Setup.exe"), []
    if getattr(sys, "frozen", False):
        return sys.executable, []
    return sys.executable, ["-m", "pc_setup_manager"]


def relaunch_as_admin(resume_file: Path | None = None) -> bool:
    """UAC 확인 창으로 관리자 권한 실행을 요청한다. 사용자가 '예'를 누르면 True."""
    if not IS_WINDOWS:
        return False
    import ctypes
    exe, args = relaunch_command()
    if resume_file:
        args = [*args, RESUME_ARG, str(resume_file)]
    params = subprocess.list2cmdline(args)
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
    return rc > 32  # 32 이하는 실패 또는 사용자가 취소


def resume_file_from_argv(argv: list[str]) -> Path | None:
    if RESUME_ARG in argv:
        i = argv.index(RESUME_ARG)
        if i + 1 < len(argv):
            p = Path(argv[i + 1])
            if p.is_file() and p.resolve().parent == paths.user_data_dir().resolve():
                return p
    return None


def open_unelevated(target: Path) -> bool:
    """관리자 권한으로 실행 중일 때 프로그램을 일반 권한으로 열기 (탐색기를 통해 실행)."""
    if not IS_WINDOWS:
        return False
    try:
        subprocess.Popen(["explorer.exe", str(target)])
        return True
    except OSError:
        return False
