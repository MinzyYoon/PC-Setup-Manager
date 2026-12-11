"""연도별 폴더 구조 생성 계획.

- 사용자가 미리 폴더를 만들 필요 없음: 드라이브 루트(또는 테스트 경로)부터 연도 폴더, 하위 폴더까지 모두 생성
- 이미 있는 폴더/파일은 건너뜀 (삭제·덮어쓰기·이름 변경 없음)
- 누적 Library: 저장된 경로가 있으면 재사용하고 새로 만들지 않음
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import __version__
from .actions import Action, Check, CreateFile, CreateFolder, Plan
from . import ai_context
from .config import ConfigError
from .layouts import ModeConfig, _check_rel


def check_root_name(name: str) -> str:
    """연도 대신 쓸 최상위 폴더 이름 검증 (한 단계 폴더 이름만, 빈 값 = 드라이브 바로 아래)."""
    name = name.strip()
    if not name:
        return ""
    if "/" in name or "\\" in name:
        raise ConfigError("최상위 폴더 이름에는 / 나 \\ 를 쓸 수 없습니다 (한 단계 이름만)")
    return _check_rel("최상위 폴더 이름", name)


@dataclass
class FolderTarget:
    base: Path  # 드라이브 루트(예: D:\) 또는 테스트 경로
    year: int
    folder_name: str | None = None  # None: 연도 폴더(2026), "": 드라이브 바로 아래, 그 외: 지정한 폴더 이름

    @property
    def year_root(self) -> Path:
        """폴더 구조가 만들어지는 최상위 폴더 (이름은 호환을 위해 유지)."""
        if self.folder_name is None:
            return self.base / str(self.year)
        return self.base / self.folder_name if self.folder_name else self.base


def _render(template: str, ctx: dict) -> str:
    out = template
    for k, v in ctx.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def _template(templates_dir: Path, rel: str, ctx: dict) -> str:
    p = templates_dir / rel
    return _render(p.read_text(encoding="utf-8"), ctx) if p.exists() else ""


# AI 도구가 자동으로 읽는 안내 파일 (최상위 폴더). 이미 있으면 건너뜀.
AI_FILES = {"AGENTS.md": "ai/AGENTS.md", "CLAUDE.md": "ai/CLAUDE.md"}


def build_folder_plan(mode: ModeConfig, target: FolderTarget, templates_dir: Path,
                      library_path: Path | None = None, include_ai_files: bool = True) -> Plan:
    root = target.year_root
    actions: list[Action] = [CreateFolder(root)]
    for rel in mode.folders:
        actions.append(CreateFolder(root / rel))
    lib_rel = None
    if mode.library.enabled:
        lib_rel = str(library_path) if library_path and Path(library_path).is_dir() else mode.library.default_relative
    ctx = {"year": target.year, "mode_name": mode.display_name, "date": date.today().isoformat(),
           "app_version": __version__, "root": str(root),
           "folder_tree": ai_context.folder_tree_md(list(mode.folders), lib_rel),
           "mode_rules": ai_context.mode_rules_md(mode.mode)}
    files = dict(mode.files)
    if include_ai_files:
        for rel, tpl in AI_FILES.items():
            files.setdefault(rel, tpl)
    for rel, tpl in files.items():
        if (templates_dir / tpl).exists() or rel not in AI_FILES:
            actions.append(CreateFile(root / rel, _template(templates_dir, tpl, ctx)))

    notes: list[str] = []
    meta: dict = {}
    lib = mode.library
    if lib.enabled:
        if library_path and Path(library_path).is_dir():
            notes.append(f"누적 Library는 기존 경로를 그대로 사용합니다 (새로 만들거나 복사하지 않음): {library_path}")
            meta["library_reused"] = Path(library_path)
        else:
            lib_root = root / lib.default_relative
            if library_path:
                notes.append(f"저장된 Library 경로({library_path})를 찾을 수 없어 새 위치에 만듭니다: {lib_root}")
            else:
                notes.append(f"누적 Library를 만들고 다음 연도부터 이 경로를 재사용합니다: {lib_root}")
            actions.append(CreateFolder(lib_root))
            for sub in lib.subfolders:
                actions.append(CreateFolder(lib_root / sub))
            actions.append(CreateFile(lib_root / "README.md", _template(templates_dir, "library/README.md", ctx)))
            meta["library_target"] = lib_root
    elif mode.mode == "company":
        notes.append("회사 PC: Career, Personal 폴더와 개인 Library는 만들거나 연결하지 않습니다.")

    plan = Plan(f"{root} 폴더 구조 생성 ({mode.display_name})", notes=notes, meta=meta)
    plan.items = Plan.of("", actions).items
    return plan.refresh()


def preview_rows(plan: Plan, root: Path) -> list[tuple[str, str, Check]]:
    """미리보기용 (연도 폴더 기준 상대 경로, 종류, 상태) 목록. 연도 폴더 밖이면 절대 경로."""
    rows = []
    for item in plan.items:
        p = getattr(item.action, "path", None)
        if p is None:
            continue
        try:
            rel = "." if p == root else str(p.relative_to(root)).replace("\\", "/")
        except ValueError:
            rel = str(p)
        rows.append((rel, item.action.category, item.check))
    return rows
