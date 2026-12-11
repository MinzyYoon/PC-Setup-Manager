"""프로그램 목록 저장소.

- 기본 목록: configs/defaults/programs.json (앱과 함께 배포, 수정하지 않음 = 최초 34개 보존)
- 사용 목록: %APPDATA%\\PCSetupManager\\programs.json (GUI에서 편집, 앱 업데이트 후에도 유지)
- 백업:     %APPDATA%\\PCSetupManager\\Backups\\programs_YYYYmmdd_HHMMSS.json (저장할 때마다 새 파일)

EXE를 다시 빌드하지 않아도 목록과 설치 설정을 바꿀 수 있다.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import date, datetime
from pathlib import Path

from . import paths
from .config import ConfigError, ProgramCatalog, parse_catalog

ACTIVE_FILE = "programs.json"
INSTALL_FIELDS = ("install_type", "installer", "versions")


def defaults_path() -> Path:
    return paths.resource_dir("configs") / "defaults" / "programs.json"


def active_path() -> Path:
    return paths.user_data_dir() / ACTIVE_FILE


def backup_dir() -> Path:
    d = paths.user_data_dir() / "Backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_json(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ConfigError(f"파일이 없습니다: {path}") from e
    except json.JSONDecodeError as e:
        raise ConfigError(f"JSON 형식 오류: {path} ({e.lineno}행) {e.msg}") from e


def load_defaults_dict() -> dict:
    return read_json(defaults_path())


def load_active_dict() -> dict:
    """사용 목록을 읽는다. 처음 실행이면 기본 목록을 복사해 만든다."""
    path = active_path()
    if not path.exists():
        data = load_defaults_dict()
        parse_catalog(data)
        data[KNOWN_KEY] = sorted(p["key"] for p in data.get("programs", []))
        data[SIG_KEY] = {p["key"]: _sig(p) for p in data.get("programs", [])}
        with open(path, "x", encoding="utf-8") as f:
            f.write(_dump(data))
        return data
    data = read_json(path)
    merged, added = merge_new_defaults(data, load_defaults_dict())
    if added:
        try:
            parse_catalog(merged)
        except ConfigError:
            return data  # 합친 결과가 맞지 않으면 기존 목록 그대로 사용
        save_active(merged)
        return merged
    return data


KNOWN_KEY = "known_default_keys"
SIG_KEY = "default_signatures"


def _sig(p: dict) -> str:
    import hashlib
    return hashlib.sha1(json.dumps(p, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _history() -> dict[str, list[str]]:
    try:
        return read_json(defaults_path().with_name("programs_history.json")).get("signatures", {})
    except ConfigError:
        return {}


def merge_new_defaults(active: dict, defaults: dict) -> tuple[dict, list[str]]:
    """앱 업데이트로 기본 목록에 새로 생긴 프로그램·카테고리·설명을 사용 목록에 더한다.

    - 사용자가 목록에서 지운 프로그램은 다시 넣지 않는다 (known_default_keys에 기록된 기본 항목).
      예전 파일에 기록이 없으면 지금 사용 목록에 있는 키를 '이미 알던 기본 항목'으로 본다.
    - 기존 항목의 설치 정의·승인 상태는 바꾸지 않고, 비어 있는 설명(description)만 채운다.
    반환: (합친 목록, 새로 추가한 프로그램 key 목록 — 설명만 채운 경우는 ['(설명)'])
    """
    data = copy.deepcopy(active)
    have = {p["key"] for p in data.get("programs", [])}
    known = set(data.get(KNOWN_KEY) or have)
    d_progs = defaults.get("programs", [])
    added = [p["key"] for p in d_progs if p["key"] not in known and p["key"] not in have]
    cats = {c["key"] for c in data.get("categories", [])}
    for c in defaults.get("categories", []):
        if c["key"] not in cats and any(p["category"] == c["key"] for p in d_progs if p["key"] in added):
            data.setdefault("categories", []).append(copy.deepcopy(c))
    for p in d_progs:
        if p["key"] in added:
            data["programs"].append(copy.deepcopy(p))
    by_key = {p["key"]: p for p in d_progs}
    # 사용자가 손대지 않은 기본 항목은 새 기본 정의로 갱신 (손댄 항목은 그대로)
    old_sigs = dict(data.get(SIG_KEY) or {})
    history = _history()
    new_sigs: dict[str, str] = {}
    updated = []
    for i, p in enumerate(data["programs"]):
        dp = by_key.get(p["key"])
        if not dp:
            continue
        cur, new = _sig(p), _sig(dp)
        if cur == new:
            new_sigs[p["key"]] = new
        elif old_sigs.get(p["key"]) == cur or cur in history.get(p["key"], ()):
            data["programs"][i] = copy.deepcopy(dp)
            new_sigs[p["key"]] = new
            updated.append(p["key"])
    desc = 0
    for p in data["programs"]:
        dp = by_key.get(p["key"])
        if dp and not p.get("description") and dp.get("description"):
            p["description"] = dp["description"]
            desc += 1
    new_known = sorted(known | {p["key"] for p in d_progs})
    changed = bool(added or desc or updated) or sorted(known) != new_known or old_sigs != new_sigs
    data[KNOWN_KEY] = new_known
    data[SIG_KEY] = new_sigs
    return data, (added + updated or (["(설명)"] if desc else []) or (["(기록)"] if changed else []))


def load_active() -> ProgramCatalog:
    return parse_catalog(load_active_dict())


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def backup_active() -> Path | None:
    src = active_path()
    if not src.exists():
        return None
    base = f"programs_{datetime.now():%Y%m%d_%H%M%S}"
    dst = backup_dir() / f"{base}.json"
    n = 0
    while dst.exists():
        n += 1
        dst = backup_dir() / f"{base}_{n}.json"
    dst.write_bytes(src.read_bytes())
    return dst


def save_active(data: dict, previous: dict | None = None) -> tuple[ProgramCatalog, Path | None]:
    """검증 → 회사 승인 보호 → 백업 → 저장. 검증 실패 시 아무것도 바꾸지 않는다."""
    data = copy.deepcopy(data)
    if previous is not None:
        protect_company_approval(data, previous)
    catalog = parse_catalog(data)
    backup = backup_active()
    tmp = active_path().with_suffix(".tmp")
    tmp.write_text(_dump(data), encoding="utf-8")
    tmp.replace(active_path())
    return catalog, backup


def _install_signature(p: dict) -> str:
    return json.dumps({k: p.get(k) for k in INSTALL_FIELDS}, sort_keys=True, ensure_ascii=False)


def protect_company_approval(new: dict, old: dict) -> list[str]:
    """회사 승인 우회 방지.

    - 새로 추가된 프로그램, 또는 설치 방식/수단/winget ID/버전이 바뀐 프로그램은 승인을 UNVERIFIED로 되돌린다.
    - winget ID나 버전 ID가 바뀌면 패키지 검증 상태도 unverified로 되돌린다.
    - 회사 기본 체크는 항상 꺼둔다.
    반환: 승인이 초기화된 프로그램 key 목록
    """
    old_by_key = {p["key"]: p for p in old.get("programs", [])}
    reset: list[str] = []
    for p in new.get("programs", []):
        p.setdefault("default_selected", {})["company"] = False
        company = p.setdefault("company", {"candidate": False, "approval": "UNVERIFIED", "note": ""})
        prev = old_by_key.get(p["key"])
        changed = prev is None or _install_signature(prev) != _install_signature(p)
        if changed:
            if company.get("approval") == "APPROVED":
                reset.append(p["key"])
            if company.get("approval") != "REJECTED":
                company["approval"] = "UNVERIFIED"
            v = p.setdefault("verification", {})
            ids = _winget_ids(p)
            if ids and not ids <= set(v.get("verified_ids") or []):
                v["package_query"] = "unverified"
                v["checked_at"] = ""
            elif not ids:
                v["package_query"] = "n/a"
    return reset


def _winget_ids(p: dict | None) -> set[str]:
    if not p:
        return set()
    ids = {o.get("winget_id") for o in (p.get("versions") or {}).get("options", []) if o.get("winget_id")}
    if (p.get("installer") or {}).get("winget_id"):
        ids.add(p["installer"]["winget_id"])
    return ids


def export_to(data: dict, path: Path) -> Path:
    parse_catalog(data)
    with open(path, "x", encoding="utf-8") as f:  # 기존 파일 덮어쓰지 않음
        f.write(_dump(data))
    return path


def import_from(path: Path, current: dict) -> tuple[dict, list[str]]:
    """가져온 목록을 검증하고, 회사 승인은 현재 목록과 설치 정의가 같은 항목만 유지한다."""
    data = read_json(path)
    parse_catalog(data)
    reset = protect_company_approval(data, current)
    return data, reset


def restore_defaults() -> tuple[ProgramCatalog, Path | None]:
    data = load_defaults_dict()
    catalog = parse_catalog(data)
    backup = backup_active()
    tmp = active_path().with_suffix(".tmp")
    tmp.write_text(_dump(data), encoding="utf-8")
    tmp.replace(active_path())
    return catalog, backup


def mark_verified(p: dict, ok: bool) -> None:
    v = p.setdefault("verification", {})
    v["package_query"] = "verified" if ok else "failed"
    v["checked_at"] = date.today().isoformat()
    v["verified_ids"] = sorted(_winget_ids(p)) if ok else []


def new_program_template(key: str, name: str, category: str) -> dict:
    return {
        "key": key, "name": name, "description": "", "category": category,
        "required": False,
        "default_selected": {"personal": False, "company": False},
        "available": {"personal": True},
        "company": {"candidate": False, "approval": "UNVERIFIED", "note": ""},
        "install_type": "MANUAL",
        "installer": {"method": "manual"},
        "official_url": "https://",
        "detect": [{"type": "registry", "name_regex": "^" + re.escape(name)}],
        "requires_admin": False,
        "post_install": [],
        "license_login": {"required": False, "note": ""},
        "depends_on": [],
        "verification": {"package_query": "n/a", "silent_install": "untested", "checked_at": "", "note": "사용자 추가"},
    }


def add_from_defaults(current: dict, keys: list[str]) -> tuple[dict, list[str]]:
    """기본 목록에 있는 프로그램 중 keys를 사용 목록에 추가한다 (기존 항목은 건드리지 않음).

    역할 프리셋이 내 목록에 없는 프로그램을 가리킬 때 사용자 확인 후 호출한다. 필요한 카테고리도 함께 추가한다.
    회사 승인은 기본 목록 값(UNVERIFIED)을 따르고, 저장 시 protect_company_approval이 다시 확인한다.
    """
    data = copy.deepcopy(current)
    defaults = load_defaults_dict()
    have = {p["key"] for p in data.get("programs", [])}
    have_cats = {c["key"] for c in data.get("categories", [])}
    def_cats = {c["key"]: c for c in defaults.get("categories", [])}
    added = []
    for p in defaults.get("programs", []):
        if p["key"] in keys and p["key"] not in have:
            if p["category"] not in have_cats and p["category"] in def_cats:
                data.setdefault("categories", []).append(copy.deepcopy(def_cats[p["category"]]))
                have_cats.add(p["category"])
            data["programs"].append(copy.deepcopy(p))
            added.append(p["key"])
    return data, added
