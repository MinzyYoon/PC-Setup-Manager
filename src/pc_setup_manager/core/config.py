"""설정 파일 로드, 검증, 사용자 변경값(기본 체크, 회사 승인) 저장."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import paths

INSTALL_TYPES = ("AUTO", "SEMI_AUTO", "MANUAL")
INSTALLER_METHODS = ("winget", "vscode_extension", "manual")
APPROVAL_VALUES = ("UNVERIFIED", "APPROVED", "REJECTED")
MODES = ("personal", "company")
PACKAGE_TRUSTED = ("verified", "id_confirmed_via_mirror")  # 자동 설치 허용 검증 상태
SCOPES = (None, "user", "machine")
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")
WINGET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{1,127}$")
EXT_ID_RE = re.compile(r"^[A-Za-z0-9-]+\.[A-Za-z0-9.-]+$")
# 설치 감지용 명령은 정해진 프로그램의 버전 확인만 허용 (임의 명령 등록 금지)
ALLOWED_VERSION_COMMANDS = {
    "git --version", "git lfs version", "python --version", "node --version", "cmake --version",
    "claude --version", "code --version", "npm --version", "blender --version", "p4 -V",
    "codex --version", "ollama --version",
}
URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(:\d+)?(/\S*)?$")
UNSAFE_OVERRIDE_CHARS = set("&|;<>`$\n\r%^")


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

    @property
    def description(self) -> str:
        return str(self.raw.get("description", "") or "")

    @property
    def approx_size_mb(self) -> int | None:
        v = self.raw.get("approx_size_mb")
        return int(v) if isinstance(v, int) and 0 <= v <= 500_000 else None

    @property
    def size_note(self) -> str:
        return str(self.raw.get("size_note", "") or "")

    @property
    def package_verified(self) -> bool:
        """검증된 winget ID인지. 검증 당시 ID 목록(verified_ids)과 지금 ID가 같아야 한다
        (JSON을 직접 고쳐 ID를 바꾸면 자동으로 미검증 처리)."""
        v = self.raw.get("verification") or {}
        if v.get("package_query") not in PACKAGE_TRUSTED:
            return False
        return set(self.all_winget_ids()) <= set(v.get("verified_ids") or [])

    def all_winget_ids(self) -> list[str]:
        ids = [v.winget_id for v in self.versions if v.winget_id]
        if self.installer.get("winget_id"):
            ids.insert(0, self.installer["winget_id"])
        return ids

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
    raw: dict = field(default_factory=dict, repr=False)

    def by_key(self, key: str) -> Program:
        for p in self.programs:
            if p.key == key:
                return p
        raise KeyError(key)

    def in_category(self, cat: str) -> list[Program]:
        return [p for p in self.programs if p.category == cat]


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
    if len(cat_keys) != len(cats):
        raise ConfigError("programs.json: 카테고리 key가 중복됩니다")
    for c in cats:
        if not KEY_RE.match(c.key) or not c.name.strip():
            raise ConfigError(f"카테고리 '{c.key}': key는 영문 소문자/숫자/_, 이름은 비울 수 없습니다")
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
        _validate_installer(where, itype, installer)
        desc = p.get("description", "")
        if not isinstance(desc, str) or len(desc) > 200 or "\n" in desc:
            raise ConfigError(f"{where}: 설명은 200자 이내 한 줄 문자열이어야 합니다")
        url = p.get("official_url", "")
        if url and not URL_RE.match(url):
            raise ConfigError(f"{where}: 공식 다운로드 URL은 https://로 시작하는 올바른 주소여야 합니다")
        if itype == "MANUAL" and not url:
            raise ConfigError(f"{where}: 수동 설치 항목에는 공식 다운로드 URL이 필요합니다")
        for probe in p.get("detect", []):
            _validate_probe(where, probe)
        if not KEY_RE.match(key):
            raise ConfigError(f"{where}: key는 영문 소문자, 숫자, _ 만 사용할 수 있습니다")
        company = p.get("company", {})
        approval = company.get("approval", "UNVERIFIED")
        if approval not in APPROVAL_VALUES:
            raise ConfigError(f"{where}: company.approval은 {APPROVAL_VALUES} 중 하나여야 합니다")
        vers = p.get("versions") or {}
        options = [VersionOption(o["key"], o["label"], o.get("winget_id")) for o in vers.get("options", [])]
        if len({o.key for o in options}) != len(options):
            raise ConfigError(f"{where}: 버전 key가 중복됩니다")
        for o in options:
            if o.winget_id and not WINGET_ID_RE.match(o.winget_id):
                raise ConfigError(f"{where}: 버전 '{o.label}'의 winget ID 형식이 잘못되었습니다")
        if options and vers.get("default") not in {o.key for o in options}:
            raise ConfigError(f"{where}: 기본 버전이 버전 목록에 없습니다")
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
    return ProgramCatalog(cats, programs, data.get("install_types", {}), data)


def _validate_installer(where: str, itype: str, inst: dict) -> None:
    allowed = {"method", "winget_id", "source", "scope", "override", "extension_id"}
    extra = set(inst) - allowed
    if extra:
        raise ConfigError(f"{where}: installer에 허용하지 않는 항목 {sorted(extra)} (임의 명령/스크립트는 지원하지 않음)")
    method = inst.get("method")
    if method == "winget":
        wid = inst.get("winget_id")
        if wid is not None and not WINGET_ID_RE.match(wid):
            raise ConfigError(f"{where}: winget ID 형식이 잘못되었습니다 ({wid})")
        if inst.get("source", "winget") != "winget":
            raise ConfigError(f"{where}: winget 소스는 공식 'winget'만 사용할 수 있습니다")
        if inst.get("scope") not in SCOPES:
            raise ConfigError(f"{where}: scope는 user, machine 또는 비워두기만 가능합니다")
        ov = inst.get("override") or ""
        if set(ov) & UNSAFE_OVERRIDE_CHARS:
            raise ConfigError(f"{where}: 추가 설치 옵션에 사용할 수 없는 문자가 있습니다 (& | ; < > ` $ % ^ 줄바꿈)")
        if any(tok in ov.split() for tok in ("--force", "--ignore-security-hash", "--ignore-local-archive-malware-scan")):
            raise ConfigError(f"{where}: 보안 검사를 우회하는 옵션은 사용할 수 없습니다")
    if method == "vscode_extension" and not EXT_ID_RE.match(inst.get("extension_id") or ""):
        raise ConfigError(f"{where}: VS Code 확장 ID 형식이 잘못되었습니다 (예: publisher.extension)")
    if itype == "MANUAL" and method != "manual":
        raise ConfigError(f"{where}: MANUAL 항목의 설치 수단은 manual이어야 합니다")
    if itype != "MANUAL" and method == "manual":
        raise ConfigError(f"{where}: 설치 수단이 manual이면 설치 방식도 MANUAL이어야 합니다")


def _validate_probe(where: str, probe: dict) -> None:
    t = probe.get("type")
    if t == "registry":
        try:
            re.compile(probe.get("name_regex", ""))
        except re.error as e:
            raise ConfigError(f"{where}: 레지스트리 이름 패턴 오류 ({e})") from e
        if not probe.get("name_regex"):
            raise ConfigError(f"{where}: 레지스트리 이름 패턴이 비어 있습니다")
    elif t == "command":
        if probe.get("command") not in ALLOWED_VERSION_COMMANDS:
            raise ConfigError(f"{where}: 감지 명령 '{probe.get('command')}'은 허용 목록에 없습니다 "
                              "(임의 명령 실행은 지원하지 않음)")
    elif t == "appx":
        if not re.match(r"^[A-Za-z0-9.*_-]+$", probe.get("name", "")):
            raise ConfigError(f"{where}: Appx 이름 형식이 잘못되었습니다")
    elif t == "vscode_extension":
        if not EXT_ID_RE.match(probe.get("extension_id", "")):
            raise ConfigError(f"{where}: VS Code 확장 ID 형식이 잘못되었습니다")
    elif t == "path":
        if not probe.get("paths"):
            raise ConfigError(f"{where}: 경로 감지에 경로가 없습니다")
    else:
        raise ConfigError(f"{where}: 알 수 없는 감지 방식 '{t}'")


def load_catalog_file(path: Path) -> ProgramCatalog:
    return parse_catalog(_read_json(path))


def load_catalog(config_dir: Path | None = None) -> ProgramCatalog:
    """기본 제공 목록(configs/defaults/programs.json)을 읽는다. 실제 사용 목록은 catalog_store.load_active()."""
    config_dir = config_dir or paths.resource_dir("configs")
    return load_catalog_file(config_dir / "defaults" / "programs.json")


def format_size(mb: int | None) -> str:
    """대략적인 용량 표기 (예: 1.5GB, 300MB)."""
    if mb is None:
        return "알 수 없음"
    if mb == 0:
        return "설치 없음 (웹)"
    return f"{mb / 1000:.1f}GB".replace(".0GB", "GB") if mb >= 1000 else f"{mb}MB"
