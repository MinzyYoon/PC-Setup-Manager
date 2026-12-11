"""설치된 프로그램 실행 대상 찾기 (사용자가 '실행'을 눌렀을 때만 사용).

찾는 순서: 시작 메뉴 바로가기(.lnk) → 감지된 실행 파일(.exe) → 설치 폴더(탐색기로 열기).
임의 명령은 실행하지 않고, 찾은 파일/폴더를 Windows 기본 동작으로 연다.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

SKIP = re.compile(r"uninstall|제거|readme|help|도움말|manual|release notes|license|website|documentation", re.I)


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def start_menu_dirs() -> list[Path]:
    dirs = []
    for env, rel in (("ProgramData", r"Microsoft\Windows\Start Menu\Programs"),
                     ("APPDATA", r"Microsoft\Windows\Start Menu\Programs")):
        base = os.environ.get(env)
        if base and Path(base, rel).is_dir():
            dirs.append(Path(base, rel))
    return dirs


def _names(program) -> list[str]:
    base = re.sub(r"\(.*?\)", "", program.name).strip()
    out = [base, program.name, program.key]
    hint = (program.raw or {}).get("launch_name") if hasattr(program, "raw") else None
    if hint:
        out.insert(0, hint)
    return [n for n in dict.fromkeys(_norm(x) for x in out) if len(n) >= 3]


def find_shortcut(program, dirs: list[Path] | None = None) -> Path | None:
    names = _names(program)
    best: tuple[int, Path] | None = None
    for d in dirs if dirs is not None else start_menu_dirs():
        for lnk in d.rglob("*.lnk"):
            stem = lnk.stem
            if SKIP.search(stem):
                continue
            s = _norm(stem)
            if not s:
                continue
            for rank, n in enumerate(names):
                if s == n or s.startswith(n) or (n.startswith(s) and len(s) >= 4):
                    score = rank * 1000 + abs(len(s) - len(n))
                    if best is None or score < best[0]:
                        best = (score, lnk)
                    break
    return best[1] if best else None


def find_launch_target(program, detection, dirs: list[Path] | None = None) -> Path | None:
    lnk = find_shortcut(program, dirs)
    if lnk:
        return lnk
    p = Path(detection.path) if detection and detection.path else None
    if p and p.suffix.lower() == ".exe" and p.is_file():
        return p
    if p and p.is_dir():
        return p
    if p and p.parent.is_dir() and p.suffix:
        return p.parent
    return None
