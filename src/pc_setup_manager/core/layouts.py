"""폴더 구조(개인/회사) 설정: 검증, 저장, 프리셋, 기본값 복원.

- 기본 구조: configs/defaults/folder_layouts.json (앱과 함께 배포, 수정하지 않음)
- 사용 구조: %APPDATA%\\PCSetupManager\\folder_layouts.json (GUI에서 편집, 업데이트 후에도 유지)
- 백업:     %APPDATA%\\PCSetupManager\\Backups\\folder_layouts_*.json
- 프리셋:   %APPDATA%\\PCSetupManager\\FolderPresets\\*.json (또는 원하는 위치)

설정에서 폴더를 지우거나 이름을 바꿔도 디스크의 기존 폴더/파일은 건드리지 않는다.
설정은 "앞으로 만들 폴더 목록"일 뿐이며, 이 앱에는 폴더 삭제·이동·이름 변경 코드가 없다.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import paths
from .config import MODES, ConfigError

ACTIVE_FILE = "folder_layouts.json"
INVALID_CHARS = set('<>:"|?*\\')
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
# 회사 모드에서 만들지 않는 폴더 (개인 자료)
COMPANY_FORBIDDEN = re.compile(r"(career|personal|library)", re.IGNORECASE)


@dataclass
class LibraryConfig:
    enabled: bool = False
    default_relative: str = "02_Projects/00_Library"
    subfolders: list[str] = field(default_factory=list)


@dataclass
class ModeConfig:
    mode: str
    display_name: str
    folders: list[str]
    files: dict[str, str]
    library: LibraryConfig = field(default_factory=LibraryConfig)


def _check_rel(where: str, rel: str) -> str:
    rel = rel.strip().replace("\\", "/").strip("/")
    if not rel:
        raise ConfigError(f"{where}: 빈 폴더 이름이 있습니다")
    parts = PurePosixPath(rel).parts
    for part in parts:
        if part in (".", ".."):
            raise ConfigError(f"{where}: '{rel}' — 상위 경로(..)는 사용할 수 없습니다")
        if set(part) & INVALID_CHARS or any(ord(c) < 32 for c in part):
            raise ConfigError(f"{where}: '{rel}' — 폴더 이름에 < > : \" | ? * 를 쓸 수 없습니다")
        if part.endswith((" ", ".")):
            raise ConfigError(f"{where}: '{rel}' — 폴더 이름은 공백이나 마침표로 끝날 수 없습니다")
        if part.split(".")[0].upper() in RESERVED:
            raise ConfigError(f"{where}: '{rel}' — Windows 예약어({part})는 폴더 이름으로 쓸 수 없습니다")
    if re.match(r"^[A-Za-z]:", rel):
        raise ConfigError(f"{where}: '{rel}' — 연도 폴더 기준 상대 경로만 쓸 수 있습니다")
    return "/".join(parts)


def parse_layout(mode: str, d: dict) -> ModeConfig:
    where = f"{'개인' if mode == 'personal' else '회사'} PC 폴더 구조"
    folders = [_check_rel(where, f) for f in d.get("folders", [])]
    if len({f.lower() for f in folders}) != len(folders):
        raise ConfigError(f"{where}: 같은 폴더가 두 번 있습니다")
    if not folders:
        raise ConfigError(f"{where}: 폴더가 하나도 없습니다")
    files = {}
    for rel, tpl in (d.get("files") or {}).items():
        files[_check_rel(where, rel)] = tpl
    lib_d = d.get("library") or {}
    lib = LibraryConfig(bool(lib_d.get("enabled", False)), lib_d.get("default_relative", "02_Projects/00_Library"),
                        [_check_rel(where + " Library", s) for s in lib_d.get("subfolders", [])])
    if lib.enabled:
        lib.default_relative = _check_rel(where + " Library", lib.default_relative)
    if mode == "company":
        bad = [f for f in folders if COMPANY_FORBIDDEN.search(f)]
        if bad:
            raise ConfigError(f"{where}: 회사 PC에는 개인 자료 폴더를 만들 수 없습니다 ({', '.join(bad)})")
        lib.enabled = False  # 회사 PC에는 개인 Library를 만들거나 연결하지 않음
    return ModeConfig(mode, d.get("display_name") or ("개인 PC" if mode == "personal" else "회사 PC"),
                      folders, files, lib)


def parse_layouts(data: dict) -> dict[str, ModeConfig]:
    layouts = data.get("layouts")
    if not isinstance(layouts, dict):
        raise ConfigError("폴더 구조 파일에 'layouts' 항목이 없습니다")
    out = {}
    for m in MODES:
        if m not in layouts:
            raise ConfigError(f"폴더 구조 파일에 '{m}' 구조가 없습니다")
        out[m] = parse_layout(m, layouts[m])
    return out


# ------------------------------------------------------------- store
def defaults_path() -> Path:
    return paths.resource_dir("configs") / "defaults" / "folder_layouts.json"


def active_path() -> Path:
    return paths.user_data_dir() / ACTIVE_FILE


def presets_dir() -> Path:
    d = paths.user_data_dir() / "FolderPresets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ConfigError(f"파일이 없습니다: {path}") from e
    except json.JSONDecodeError as e:
        raise ConfigError(f"JSON 형식 오류: {path} ({e.lineno}행) {e.msg}") from e


def _dump(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, indent=2) + "\n"


def load_defaults_dict() -> dict:
    return _read(defaults_path())


def load_active_dict() -> dict:
    path = active_path()
    if not path.exists():
        data = load_defaults_dict()
        parse_layouts(data)
        with open(path, "x", encoding="utf-8") as f:
            f.write(_dump(data))
        return data
    return _read(path)


def load_active() -> dict[str, ModeConfig]:
    return parse_layouts(load_active_dict())


def _backup() -> Path | None:
    src = active_path()
    if not src.exists():
        return None
    bdir = paths.user_data_dir() / "Backups"
    bdir.mkdir(parents=True, exist_ok=True)
    base = f"folder_layouts_{datetime.now():%Y%m%d_%H%M%S}"
    dst, n = bdir / f"{base}.json", 0
    while dst.exists():
        n += 1
        dst = bdir / f"{base}_{n}.json"
    dst.write_bytes(src.read_bytes())
    return dst


def save_active(data: dict) -> tuple[dict[str, ModeConfig], Path | None]:
    """검증 → 백업 → 저장. 검증에 실패하면 아무것도 바꾸지 않는다."""
    data = copy.deepcopy(data)
    for m in MODES:  # 저장 형식 정리 (경로 구분자 통일)
        lay = data["layouts"][m]
        lay["folders"] = [f.strip().replace("\\", "/").strip("/") for f in lay.get("folders", [])]
    parsed = parse_layouts(data)
    data["layouts"]["company"].setdefault("library", {})["enabled"] = False
    backup = _backup()
    tmp = active_path().with_suffix(".tmp")
    tmp.write_text(_dump(data), encoding="utf-8")
    tmp.replace(active_path())
    return parsed, backup


def save_preset(data: dict, path: Path) -> Path:
    parse_layouts(data)
    with open(path, "x", encoding="utf-8") as f:  # 기존 파일 덮어쓰지 않음
        f.write(_dump(data))
    return path


def load_preset(path: Path) -> dict:
    data = _read(path)
    parse_layouts(data)
    return data


def restore_defaults() -> tuple[dict[str, ModeConfig], Path | None]:
    return save_active(load_defaults_dict())


def load_mode(mode: str, config_dir: Path | None = None) -> ModeConfig:
    """기본 구조 파일에서 한 모드를 읽는다 (테스트/기본값 확인용)."""
    config_dir = config_dir or paths.resource_dir("configs")
    return parse_layouts(_read(config_dir / "defaults" / "folder_layouts.json"))[mode]
