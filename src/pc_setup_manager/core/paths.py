"""앱 리소스와 사용자 데이터 경로.

- 리소스(configs/, templates/): EXE 옆 폴더가 있으면 우선 사용, 없으면 EXE에 포함된 기본값 사용.
- 사용자 데이터: %APPDATA%\\PCSetupManager (테스트에서는 PCSM_CONFIG_HOME 환경 변수로 변경).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _bundle_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # PyInstaller 압축 해제 위치
    return Path(__file__).resolve().parents[3]  # 저장소 루트 (src/pc_setup_manager/core → 루트)


def _exe_dir() -> Path | None:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return None


def portable_root() -> Path | None:
    """휴대용 폴더 버전(PC_Setup.exe + runtime/ + app/)으로 실행 중이면 그 최상위 폴더."""
    if getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    root = exe.parent.parent
    if exe.parent.name.lower() == "runtime" and (root / "PC_Setup.exe").is_file() and (root / "app").is_dir():
        return root
    return None


def resource_dir(name: str) -> Path:
    """configs 또는 templates 폴더 경로. EXE 옆 폴더(사용자 수정본)를 우선한다."""
    exe = _exe_dir()
    if exe and (exe / name).is_dir():
        return exe / name
    return _bundle_root() / name


def user_data_dir() -> Path:
    override = os.environ.get("PCSM_CONFIG_HOME")
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "PCSetupManager"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "PCSetupManager"
    base.mkdir(parents=True, exist_ok=True)
    return base


def app_log_dir() -> Path:
    d = user_data_dir() / "Logs"
    d.mkdir(parents=True, exist_ok=True)
    return d
