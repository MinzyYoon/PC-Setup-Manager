"""앱 설정 (%APPDATA%\\PCSetupManager\\settings.json): 누적 Library 경로 등."""
from __future__ import annotations

import json
from pathlib import Path

from . import paths

FILE = "settings.json"


def _path() -> Path:
    return paths.user_data_dir() / FILE


def load() -> dict:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(**values) -> dict:
    data = load()
    data.update(values)
    tmp = _path().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_path())
    return data


def library_path() -> Path | None:
    p = load().get("library_path")
    return Path(p) if p else None
