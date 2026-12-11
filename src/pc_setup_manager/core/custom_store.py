"""사용자 프리셋 저장 (역할 프리셋 / 폴더 구조 프리셋 공용).

- 사용자 파일(%APPDATA%\\PCSetupManager\\<파일>)이 없으면 기본 파일을 복사해 시작
- 저장 전 검증 → 기존 파일 백업(Backups) → 임시 파일 작성 후 교체
- 삭제는 사용자가 저장한 프리셋(custom: true)만 가능
"""
from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import paths
from .config import ConfigError


def _user_path(file: str) -> Path:
    return paths.user_data_dir() / file


def _load(file: str, defaults: Path) -> dict:
    p = _user_path(file)
    src = p if p.is_file() else defaults
    return json.loads(src.read_text(encoding="utf-8"))


def _save(file: str, data: dict, parse: Callable[[dict], object]) -> None:
    parse(data)  # 검증 실패 시 ConfigError, 아무것도 바꾸지 않음
    p = _user_path(file)
    if p.is_file():
        bdir = paths.user_data_dir() / "Backups"
        bdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        (bdir / f"{p.stem}_{stamp}.json").write_bytes(p.read_bytes())
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def add_preset(file: str, defaults: Path, parse: Callable[[dict], object], preset: dict) -> dict:
    name = str(preset.get("name", "")).strip()
    if not name or len(name) > 40:
        raise ConfigError("프리셋 이름은 1~40자로 입력하세요")
    data = copy.deepcopy(_load(file, defaults))
    presets = data.setdefault("presets", [])
    if any(p.get("name") == name for p in presets):
        raise ConfigError(f"같은 이름의 프리셋이 있습니다: {name}")
    keys = {p.get("key") for p in presets}
    n = 1
    while f"my_{n}" in keys:
        n += 1
    entry = dict(preset, key=f"my_{n}", name=name, custom=True)
    presets.append(entry)
    _save(file, data, parse)
    return entry


def delete_preset(file: str, defaults: Path, parse: Callable[[dict], object], key: str) -> None:
    data = copy.deepcopy(_load(file, defaults))
    presets = data.get("presets", [])
    target = next((p for p in presets if p.get("key") == key), None)
    if target is None or not target.get("custom"):
        raise ConfigError("내가 저장한 프리셋만 삭제할 수 있습니다")
    data["presets"] = [p for p in presets if p.get("key") != key]
    _save(file, data, parse)
