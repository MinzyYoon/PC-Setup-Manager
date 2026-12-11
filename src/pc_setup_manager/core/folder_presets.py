"""폴더 구조 프리셋 (기본 / 심플 / 아티스트 / TA / 개발자). 설치 프로그램 프리셋과는 별개.

- 기본: configs/defaults/folder_presets.json, 수정본: %APPDATA%\\PCSetupManager\\folder_presets.json
- 회사 PC에서는 Career/Personal/Library 폴더를 자동으로 빼고 Library를 끈다 (layouts.parse_layout 규칙 그대로)
- 00_PC_Setup 안내 문서(README 등)는 현재 폴더 구조 설정의 파일 목록을 그대로 쓴다
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .config import ConfigError
from .layouts import COMPANY_FORBIDDEN, ModeConfig, parse_layout
from .role_presets import KEY_RE

FILE = "folder_presets.json"
MINE = "mine"  # '내 구조 (직접 편집한 것)'


@dataclass
class FolderPreset:
    key: str
    name: str
    description: str = ""
    folders: list[str] = field(default_factory=list)
    library: dict = field(default_factory=dict)
    custom: bool = False


def defaults_path() -> Path:
    return paths.resource_dir("configs") / "defaults" / FILE


def user_path() -> Path:
    return paths.user_data_dir() / FILE


def parse(data: dict) -> list[FolderPreset]:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ConfigError("folder_presets.json: schema_version 1이 필요합니다")
    out, seen = [], {MINE}
    for i, d in enumerate(data.get("presets") or []):
        key = d.get("key")
        if not isinstance(key, str) or not KEY_RE.match(key) or key in seen:
            raise ConfigError(f"folder_presets.json presets[{i}]: key가 잘못되었거나 중복입니다 ({key!r})")
        seen.add(key)
        p = FolderPreset(key, str(d.get("name") or key), str(d.get("description", "")),
                         list(d.get("folders") or []), dict(d.get("library") or {}), bool(d.get("custom", False)))
        parse_layout("personal", {"folders": p.folders, "library": p.library})  # 폴더 이름 검증
        out.append(p)
    return out


def load() -> list[FolderPreset]:
    """기본 프리셋은 항상 앱에 들어 있는 최신 정의를 쓰고, 사용자 파일에서는 '내 프리셋'(custom)만 더한다."""
    path = defaults_path()
    try:
        items = parse(json.loads(path.read_text(encoding="utf-8")))
        if user_path().is_file():
            path = user_path()
            items += [p for p in parse(json.loads(path.read_text(encoding="utf-8"))) if p.custom]
        return items
    except (OSError, json.JSONDecodeError) as e:
        raise ConfigError(f"폴더 구조 프리셋을 읽을 수 없습니다: {path} ({e})") from e


def build_mode(preset: FolderPreset, mode: str, base: ModeConfig) -> tuple[ModeConfig, list[str]]:
    """프리셋을 해당 모드의 폴더 구조로 만든다. 반환: (구조, 회사 모드에서 뺀 폴더 목록)."""
    folders = list(preset.folders)
    removed: list[str] = []
    if mode == "company":
        removed = [f for f in folders if COMPANY_FORBIDDEN.search(f)]
        folders = [f for f in folders if f not in removed]
    top = {f.split("/")[0].lower() for f in folders}
    files = {rel: tpl for rel, tpl in base.files.items() if rel.split("/")[0].lower() in top}
    cfg = parse_layout(mode, {"display_name": base.display_name, "folders": folders, "files": files,
                              "library": preset.library if mode == "personal" else {}})
    return cfg, removed


def add_custom(name: str, layout: ModeConfig, description: str = "") -> FolderPreset:
    from dataclasses import asdict

    from .custom_store import add_preset
    lib = asdict(layout.library) if layout.library.enabled else {}
    d = add_preset(FILE, defaults_path(), parse, {"name": name, "description": description or "내가 저장한 폴더 구조",
                                                   "folders": list(layout.folders), "library": lib})
    return FolderPreset(d["key"], d["name"], d["description"], d["folders"], d["library"], True)


def delete_custom(key: str) -> None:
    from .custom_store import delete_preset
    delete_preset(FILE, defaults_path(), parse, key)
