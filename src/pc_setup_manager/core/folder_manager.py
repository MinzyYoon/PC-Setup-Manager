"""연도별 폴더 구조 생성 계획."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import __version__
from .actions import Action, Check, CreateFile, CreateFolder, Plan
from .config import ModeConfig


@dataclass
class FolderTarget:
    base: Path  # 드라이브 루트(예: D:\) 또는 테스트 경로
    year: int

    @property
    def year_root(self) -> Path:
        return self.base / str(self.year)


def _render(template: str, ctx: dict) -> str:
    out = template
    for k, v in ctx.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def build_folder_plan(mode: ModeConfig, target: FolderTarget, templates_dir: Path) -> Plan:
    root = target.year_root
    actions: list[Action] = [CreateFolder(root)]
    for rel in mode.folders:
        actions.append(CreateFolder(root / rel))
    ctx = {"year": target.year, "mode_name": mode.display_name, "date": date.today().isoformat(),
           "app_version": __version__}
    for rel, tpl in mode.files.items():
        tpl_path = templates_dir / tpl
        content = _render(tpl_path.read_text(encoding="utf-8"), ctx) if tpl_path.exists() else ""
        actions.append(CreateFile(root / rel, content))
    plan = Plan.of(f"{root} 폴더 구조 생성 ({mode.display_name})", actions)
    return plan.refresh()


def preview_rows(plan: Plan, root: Path) -> list[tuple[str, str, Check]]:
    """미리보기용 (상대 경로, 종류, 상태) 목록."""
    rows = []
    for item in plan.items:
        p = getattr(item.action, "path", None)
        if p is None:
            continue
        rel = "." if p == root else str(p.relative_to(root)).replace("\\", "/")
        rows.append((rel, item.action.category, item.check))
    return rows
