"""AI 도구(Claude Code, Codex, Cursor 등)가 자동으로 읽을 수 있는 환경 정보 파일.

- 최상위 폴더의 AGENTS.md / CLAUDE.md: 폴더 구조 생성 시 템플릿으로 한 번만 만든다 (기존 파일은 건드리지 않음)
- 00_PC_Setup/ENVIRONMENT.json: 세팅이 끝날 때마다 갱신한다.
  앱이 만든 파일("generated_by")일 때만 교체하고, 이전 파일은 Logs에 백업한다.
  사용자가 직접 만든 같은 이름의 파일은 덮어쓰지 않는다.
"""
from __future__ import annotations

import json
import os
import platform
from datetime import datetime
from pathlib import Path

from .. import __version__

GENERATED_BY = "PC Setup Manager"
ENV_FILE = "ENVIRONMENT.json"

# 폴더 이름(번호 접두사 제외, 소문자) → 용도
PURPOSES = {
    "pc_setup": "PC 설정·설치 목록·로그·이 앱 보관 (ENVIRONMENT.json 위치)",
    "configs": "설치 구성(JSON) 저장",
    "scripts": "자동화 스크립트",
    "templates": "템플릿",
    "logs": "PC Setup Manager 실행 로그",
    "release": "PC Setup Manager 배포 파일",
    "work": "업무 파일",
    "projects": "프로젝트 작업 폴더",
    "library": "누적 에셋 Library (텍스처·메시·셰이더·스크립트 등 재사용 자료)",
    "career": "커리어·포트폴리오 (개인 PC 전용)",
    "personal": "개인 파일 (개인 PC 전용)",
    "references": "레퍼런스 자료",
    "temp": "임시 파일 (정리 전 자료, 삭제해도 되는 것)",
    "downloads": "임시 다운로드",
    "captures": "스크린샷·캡처",
    "recordings": "화면 녹화",
    "unsorted": "분류 전 자료",
}


def _strip_prefix(name: str) -> str:
    head, sep, rest = name.partition("_")
    return rest if sep and head.isdigit() else name


def purpose_of(rel: str) -> str:
    name = _strip_prefix(rel.rstrip("/").rsplit("/", 1)[-1]).lower()
    return PURPOSES.get(name, "")


def folder_map(folders: list[str], library_rel: str | None = None) -> list[dict]:
    out = [{"path": f, "purpose": purpose_of(f)} for f in folders]
    if library_rel and library_rel not in folders:
        out.append({"path": library_rel, "purpose": PURPOSES["library"]})
    return out


def folder_tree_md(folders: list[str], library_rel: str | None = None) -> str:
    """AGENTS.md에 넣을 폴더 표 (최상위와 한 단계 아래까지)."""
    lines = ["| 폴더 | 용도 |", "|---|---|"]
    for row in folder_map(folders, library_rel):
        if row["path"].count("/") > 1:
            continue
        lines.append(f"| `{row['path']}/` | {row['purpose'] or '-'} |")
    return "\n".join(lines)


def mode_rules_md(mode: str) -> str:
    if mode == "company":
        return ("- 회사 PC입니다. 사내 보안 정책과 관리자 권한을 우회하는 작업(정책 해제, 권한 상승, 보안 프로그램 중지 등)을 하지 마세요.\n"
                "- 회사 승인되지 않은 프로그램을 설치하거나 외부로 회사 파일을 보내지 마세요.\n"
                "- 개인 파일(Career, Personal)은 이 PC에 두지 않습니다.")
    return ("- 개인 PC입니다. 그래도 시스템 설정 변경, 프로그램 설치·제거 전에는 사용자에게 먼저 확인하세요.\n"
            "- Career, Personal 폴더가 있다면 개인 자료이므로 요청 없이 읽거나 옮기지 마세요.")


def build_environment(*, mode: str, mode_name: str, root: Path, folders: list[str],
                      library_path: str | None, programs: list[dict], winget_version: str | None,
                      is_admin_member: bool | None) -> dict:
    return {
        "generated_by": GENERATED_BY,
        "app_version": __version__,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "note": "PC Setup Manager가 세팅 후 자동으로 만든 환경 요약입니다. AI 도구나 스크립트가 이 PC의 폴더 구조와 설치 프로그램을 파악할 때 읽습니다. 직접 고치면 다음 세팅 때 덮어쓰지 않습니다(generated_by를 지우면).",
        "pc": {
            "mode": mode,
            "mode_name": mode_name,
            "os": platform.platform(),
            "machine": platform.machine(),
            "winget_version": winget_version,
            "is_admin_member": is_admin_member,
        },
        "root": str(root),
        "folders": folder_map(folders),
        "library_path": library_path,
        "programs": programs,
        "rules": mode_rules_md(mode).replace("- ", "").split("\n"),
    }


def program_entries(catalog, detections: dict, mode: str) -> list[dict]:
    """설치 확인된 프로그램 + 확인 결과가 있는 항목만 담는다 (미확인 항목은 넣지 않음)."""
    out = []
    for p in catalog.programs:
        if not p.visible_in(mode):
            continue
        d = detections.get(p.key)
        if d is None or d.installed is None:
            continue
        out.append({"key": p.key, "name": p.name, "category": p.category, "installed": bool(d.installed),
                    "version": d.version or "", "path": d.path or ""})
    return out


def write_environment(setup_dir: Path, data: dict) -> tuple[bool, str]:
    """ENVIRONMENT.json 저장. 반환: (저장 여부, 메시지)."""
    target = Path(setup_dir) / ENV_FILE
    if target.exists():
        try:
            old = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = None
        if not isinstance(old, dict) or old.get("generated_by") != GENERATED_BY:
            return False, f"{target}는 직접 만든 파일이라 덮어쓰지 않았습니다"
        logs = Path(setup_dir) / "Logs"
        logs.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = logs / f"ENVIRONMENT_{stamp}.json"
        n = 1
        while backup.exists():
            backup = logs / f"ENVIRONMENT_{stamp}_{n}.json"
            n += 1
        backup.write_bytes(target.read_bytes())
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return True, f"환경 요약 저장: {target}"
