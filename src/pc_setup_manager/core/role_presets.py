"""역할 프리셋 (공통 기본 / 아티스트 / TA / 개발자 / 전체).

- 기본: configs/defaults/role_presets.json (보존)
- 수정본: %APPDATA%\\PCSetupManager\\role_presets.json 이 있으면 그것을 사용
- 프리셋은 '체크할 프로그램 키 목록'일 뿐이다. 설치 방식·검증·회사 승인 규칙은 programs.json을 그대로 따른다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .config import ConfigError, ProgramCatalog

FILE = "role_presets.json"
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")


@dataclass
class RolePreset:
    key: str
    name: str
    description: str = ""
    programs: list[str] = field(default_factory=list)
    all: bool = False
    custom: bool = False  # 사용자가 저장한 프리셋 (선택 그대로 적용, 삭제 가능)


@dataclass
class Resolved:
    keys: set[str]            # 체크할 키
    missing: list[str]        # 내 프로그램 목록에 없는 키
    not_selectable: list[str]  # 목록에는 있지만 이 모드에서 선택 불가 (회사 미승인 등)


def defaults_path() -> Path:
    return paths.resource_dir("configs") / "defaults" / FILE


def user_path() -> Path:
    return paths.user_data_dir() / FILE


def parse(data: dict) -> list[RolePreset]:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ConfigError("role_presets.json: schema_version 1이 필요합니다")
    out, seen = [], set()
    for i, d in enumerate(data.get("presets") or []):
        where = f"role_presets.json presets[{i}]"
        key, name = d.get("key"), d.get("name")
        if not isinstance(key, str) or not KEY_RE.match(key) or key in seen:
            raise ConfigError(f"{where}: key가 잘못되었거나 중복입니다 ({key!r})")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"{where}: name이 필요합니다")
        progs = d.get("programs", [])
        if not isinstance(progs, list) or not all(isinstance(k, str) and KEY_RE.match(k) for k in progs):
            raise ConfigError(f"{where}: programs는 프로그램 키 목록이어야 합니다")
        seen.add(key)
        out.append(RolePreset(key, name.strip(), str(d.get("description", "")), list(dict.fromkeys(progs)),
                              bool(d.get("all", False)), bool(d.get("custom", False))))
    if not out:
        raise ConfigError("role_presets.json: 프리셋이 없습니다")
    return out


def load() -> list[RolePreset]:
    """기본 프리셋은 항상 앱에 들어 있는 최신 정의를 쓰고, 사용자 파일에서는 '내 프리셋'(custom)만 더한다."""
    path = defaults_path()
    try:
        items = parse(json.loads(path.read_text(encoding="utf-8")))
        if user_path().is_file():
            path = user_path()
            items += [p for p in parse(json.loads(path.read_text(encoding="utf-8"))) if p.custom]
        return items
    except (OSError, json.JSONDecodeError) as e:
        raise ConfigError(f"역할 프리셋을 읽을 수 없습니다: {path} ({e})") from e


def resolve(preset: RolePreset, catalog: ProgramCatalog, mode: str) -> Resolved:
    known = {p.key: p for p in catalog.programs}
    if preset.all:
        wanted = [p.key for p in catalog.programs]
    elif preset.custom:  # 저장한 선택 그대로 (필수도 저장 당시 선택 여부를 따름)
        wanted = list(preset.programs)
    else:
        wanted = list(dict.fromkeys([p.key for p in catalog.programs if p.required] + preset.programs))
    keys, missing, blocked = set(), [], []
    for k in wanted:
        p = known.get(k)
        if p is None:
            missing.append(k)
        elif p.selectable_in(mode):
            keys.add(k)
        elif p.visible_in(mode):
            blocked.append(k)
    return Resolved(keys, missing, blocked)


def add_custom(name: str, programs: list[str], description: str = "") -> RolePreset:
    from .custom_store import add_preset
    d = add_preset(FILE, defaults_path(), parse, {"name": name, "description": description or "내가 저장한 프리셋",
                                                   "programs": list(dict.fromkeys(programs)), "custom": True})
    return RolePreset(d["key"], d["name"], d["description"], d["programs"], False, True)


def delete_custom(key: str) -> None:
    from .custom_store import delete_preset
    delete_preset(FILE, defaults_path(), parse, key)
