"""설정 파일 로드, 검증, 사용자 변경값(기본 체크, 회사 승인) 저장."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import paths

INSTALL_TYPES = ("AUTO", "SEMI_AUTO", "MANUAL")
INSTALLER_METHODS = ("winget", "vscode_extension", "manual")
APPROVAL_VALUES = ("UNVERIFIED", "APPROVED", "REJECTED")
MODES = ("personal", "company")
USER_OVERRIDES_FILE = "user_programs.json"


class ConfigError(Exception):
    """설정 파일 형식 오류. 메시지는 화면에 그대로 표시된다."""


@dataclass
class VersionOption:
    key: str
    label: str
    winget_id: str | None = None


@dataclass
class Program:
    key: str
    name: str
    category: str
    required: bool
    default_selected: dict[str, bool]
    available_personal: bool
    company_candidate: bool
    company_approval: str
    company_note: str
    install_type: str
    installer: dict[str, Any]
    official_url: str
    detect: list[dict[str, Any]]
    requires_admin: bool
    post_install: list[str]
    license_login: dict[str, Any]
    depends_on: list[str]
    versions: list[VersionOption] = field(default_factory=list)
    default_version: str | None = None
    version_note: str = ""
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    def visible_in(self, mode: str) -> bool:
        if mode == "personal":
            return self.available_personal
        return self.company_candidate and self.company_approval != "REJECTED"

    def selectable_in(self, mode: str) -> bool:
        if mode == "personal":
            return self.available_personal
        return self.company_candidate and self.company_approval == "APPROVED"

    def winget_id_for(self, version_key: str | None) -> str | None:
        if self.versions:
            key = version_key or self.default_version
            for v in self.versions:
                if v.key == key:
                    return v.winget_id
            return self.versions[0].winget_id
        return self.installer.get("winget_id")


@dataclass
class Category:
    key: str
    name: str


@dataclass
class ProgramCatalog:
    categories: list[Category]
    programs: list[Program]
    install_types: dict[str, str]

    def by_key(self, key: str) -> Program:
        for p in self.programs:
            if p.key == key:
                return p
        raise KeyError(key)

    def in_category(self, cat: str) -> list[Program]:
        return [p for p in self.programs if p.category == cat]


@dataclass
class ModeConfig:
    mode: str
    display_name: str
    folders: list[str]
    files: dict[str, str]


def _read_json(path: Path) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError as e:
        raise ConfigError(f"설정 파일이 없습니다: {path}") from e
    except json.JSONDecodeError as e:
        raise ConfigError(f"JSON 형식 오류: {path} ({e.lineno}행 {e.colno}열) {e.msg}") from e


def _require(d: dict, key: str, where: str) -> Any:
    if key not in d:
        raise ConfigError(f"{where}: '{key}' 항목이 없습니다")
    return d[key]


def parse_catalog(data: dict) -> ProgramCatalog:
    cats = [Category(c["key"], c["name"]) for c in _require(data, "categories", "programs.json")]
    cat_keys = {c.key for c in cats}
    programs: list[Program] = []
    seen: set[str] = set()
    for i, p in enumerate(_require(data, "programs", "programs.json")):
        where = f"programs.json 프로그램 #{i + 1} ({p.get('key', '?')})"
        key = _require(p, "key", where)
        if key in seen:
            raise ConfigError(f"{where}: key가 중복됩니다")
        seen.add(key)
        if _require(p, "category", where) not in cat_keys:
            raise ConfigError(f"{where}: 알 수 없는 카테고리 '{p['category']}'")
        itype = _require(p, "install_type", where)
        if itype not in INSTALL_TYPES:
            raise ConfigError(f"{where}: install_type은 {INSTALL_TYPES} 중 하나여야 합니다")
        installer = _require(p, "installer", where)
        method = installer.get("method")
        if method not in INSTALLER_METHODS:
            raise ConfigError(f"{where}: installer.method는 {INSTALLER_METHODS} 중 하나여야 합니다")
        if itype == "MANUAL" and method != "manual":
            raise ConfigError(f"{where}: MANUAL 항목의 installer.method는 manual이어야 합니다")
        company = p.get("company", {})
        approval = company.get("approval", "UNVERIFIED")
        if approval not in APPROVAL_VALUES:
            raise ConfigError(f"{where}: company.approval은 {APPROVAL_VALUES} 중 하나여야 합니다")
        vers = p.get("versions") or {}
        options = [VersionOption(o["key"], o["label"], o.get("winget_id")) for o in vers.get("options", [])]
        if method == "winget" and not options and not installer.get("winget_id"):
            raise ConfigError(f"{where}: winget 설치 항목에 winget_id가 없습니다")
        ds = p.get("default_selected", {})
        programs.append(Program(
            key=key,
            name=_require(p, "name", where),
            category=p["category"],
            required=bool(p.get("required", False)),
            default_selected={m: bool(ds.get(m, False)) for m in MODES},
            available_personal=bool(p.get("available", {}).get("personal", True)),
            company_candidate=bool(company.get("candidate", False)),
            company_approval=approval,
            company_note=company.get("note", ""),
            install_type=itype,
            installer=installer,
            official_url=p.get("official_url", ""),
            detect=p.get("detect", []),
            requires_admin=bool(p.get("requires_admin", False)),
            post_install=p.get("post_install", []),
            license_login=p.get("license_login", {}),
            depends_on=p.get("depends_on", []),
            versions=options,
            default_version=vers.get("default"),
            version_note=vers.get("note", ""),
            raw=p,
        ))
    for prog in programs:
        for dep in prog.depends_on:
            if dep not in seen:
                raise ConfigError(f"{prog.key}: depends_on '{dep}' 프로그램이 목록에 없습니다")
    # 회사 모드 기본 체크는 항상 꺼둔다 (요구사항)
    for prog in programs:
        prog.default_selected["company"] = False
    return ProgramCatalog(cats, programs, data.get("install_types", {}))


def load_catalog(config_dir: Path | None = None, apply_overrides: bool = True) -> ProgramCatalog:
    config_dir = config_dir or paths.resource_dir("configs")
    catalog = parse_catalog(_read_json(config_dir / "programs.json"))
    if apply_overrides:
        apply_user_overrides(catalog, load_user_overrides())
    return catalog


def load_mode(mode: str, config_dir: Path | None = None) -> ModeConfig:
    if mode not in MODES:
        raise ConfigError(f"알 수 없는 모드: {mode}")
    config_dir = config_dir or paths.resource_dir("configs")
    d = _read_json(config_dir / f"{mode}.json")
    folders = _require(d, "folders", f"{mode}.json")
    for f in folders:
        if Path(f).is_absolute() or ".." in Path(f).parts:
            raise ConfigError(f"{mode}.json: 폴더는 연도 폴더 기준 상대 경로여야 합니다 ({f})")
    return ModeConfig(mode, d.get("display_name", mode), folders, d.get("files", {}))


# ---- 사용자 변경값 (개인 기본 체크 목록, 회사 승인 상태) ----

def load_user_overrides() -> dict:
    path = paths.user_data_dir() / USER_OVERRIDES_FILE
    if not path.exists():
        return {}
    try:
        return _read_json(path)
    except ConfigError:
        return {}


def apply_user_overrides(catalog: ProgramCatalog, overrides: dict) -> None:
    personal_defaults = overrides.get("personal_default_selected")
    approvals = overrides.get("company_approval", {})
    for p in catalog.programs:
        if personal_defaults is not None:
            p.default_selected["personal"] = p.key in personal_defaults
        if approvals.get(p.key) in APPROVAL_VALUES:
            p.company_approval = approvals[p.key]


def save_user_overrides(*, personal_default_selected: list[str] | None = None,
                        company_approval: dict[str, str] | None = None) -> Path:
    """앱 전용 사용자 설정 파일만 갱신한다 (작업 폴더의 파일은 건드리지 않음)."""
    data = load_user_overrides()
    if personal_default_selected is not None:
        data["personal_default_selected"] = sorted(personal_default_selected)
    if company_approval is not None:
        data.setdefault("company_approval", {}).update(
            {k: v for k, v in company_approval.items() if v in APPROVAL_VALUES})
    path = paths.user_data_dir() / USER_OVERRIDES_FILE
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path
