"""AI 도구 탭 목록 (설치 대상이 아닌 '알아보기'용 카탈로그).

- 기본: configs/defaults/ai_tools.json (앱에 포함)
- 온라인 목록: 설정 ai_feed_url(https)이 있으면 내려받아 검증 후 %APPDATA%\\PCSetupManager\\ai_tools.json에 저장하고,
  기본 목록보다 updated_at이 새로우면 그것을 사용. 내려받은 파일은 데이터로만 읽고 실행하지 않는다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .config import URL_RE, ConfigError

KEY_RE = re.compile(r"^[a-z0-9_]{1,40}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ROLES = {"artist": "아티스트", "ta": "TA", "developer": "개발자"}
MAX_BYTES = 512 * 1024
CACHE_FILE = "ai_tools.json"
DEFAULT_FEED_URL = "https://raw.githubusercontent.com/MinzyYoon/pc-setup-manager/main/configs/defaults/ai_tools.json"


@dataclass
class AiTool:
    key: str
    name: str
    kind: str
    roles: list[str]
    price: str
    description: str
    url: str
    company_note: str
    added: str
    program: str | None = None

    @property
    def local(self) -> bool:
        return self.kind == "local" or "내 PC" in self.company_note


@dataclass
class AiCatalog:
    updated_at: str
    baseline: str
    kinds: dict[str, str]
    tools: list[AiTool] = field(default_factory=list)
    source: str = "기본 목록"


def _text(v, where: str, limit: int = 200) -> str:
    if not isinstance(v, str) or "\n" in v or len(v) > limit:
        raise ConfigError(f"{where}: 글자 형식이 잘못되었습니다")
    return v.strip()


def parse(d: dict) -> AiCatalog:
    if not isinstance(d, dict) or d.get("schema_version") != 1:
        raise ConfigError("AI 도구 목록: schema_version 1이 아닙니다")
    kinds = {str(k): _text(v, "kinds", 40) for k, v in (d.get("kinds") or {}).items()}
    tools, seen = [], set()
    for i, t in enumerate(d.get("tools") or []):
        where = f"AI 도구 #{i + 1}"
        key = t.get("key", "")
        if not KEY_RE.match(key) or key in seen:
            raise ConfigError(f"{where}: key가 잘못되었거나 중복입니다")
        seen.add(key)
        if t.get("kind") not in kinds:
            raise ConfigError(f"{where}: 알 수 없는 종류 {t.get('kind')}")
        url = t.get("url", "")
        if not URL_RE.match(url):
            raise ConfigError(f"{where}: https 주소가 아닙니다")
        roles = [r for r in t.get("for") or [] if r in ROLES]
        added = t.get("added", "")
        if not DATE_RE.match(added):
            raise ConfigError(f"{where}: added 날짜 형식(YYYY-MM-DD)이 잘못되었습니다")
        prog = t.get("program")
        if prog is not None and not KEY_RE.match(str(prog)):
            raise ConfigError(f"{where}: program 형식이 잘못되었습니다")
        tools.append(AiTool(key, _text(t.get("name"), where, 60), t["kind"], roles, _text(t.get("price", ""), where, 60),
                            _text(t.get("description", ""), where), url, _text(t.get("company_note", ""), where),
                            added, prog))
    upd, base = d.get("updated_at", ""), d.get("baseline", "")
    if not DATE_RE.match(upd) or not DATE_RE.match(base):
        raise ConfigError("AI 도구 목록: 날짜 형식이 잘못되었습니다")
    return AiCatalog(upd, base, kinds, tools)


def defaults_path() -> Path:
    return paths.resource_dir("configs") / "defaults" / "ai_tools.json"


def cache_path() -> Path:
    return paths.user_data_dir() / CACHE_FILE


def load() -> AiCatalog:
    cat = parse(json.loads(defaults_path().read_text(encoding="utf-8")))
    if cache_path().is_file():
        try:
            cached = parse(json.loads(cache_path().read_text(encoding="utf-8")))
            if cached.updated_at >= cat.updated_at:
                cached.source = "온라인 목록"
                return cached
        except (OSError, ValueError, ConfigError):
            pass
    return cat


def fetch(url: str, opener=None) -> AiCatalog:
    """온라인 목록 내려받기 → 검증 → 캐시 저장. 실패하면 ConfigError (기존 목록은 그대로)."""
    if not URL_RE.match(url or ""):
        raise ConfigError("온라인 목록 주소는 https:// 로 시작해야 합니다")
    import urllib.request
    try:
        if opener is None:
            with urllib.request.urlopen(url, timeout=8) as r:  # noqa: S310 - https만 허용
                raw = r.read(MAX_BYTES + 1)
        else:
            raw = opener(url)
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"온라인 목록을 내려받지 못했어요: {e}") from e
    if len(raw) > MAX_BYTES:
        raise ConfigError("온라인 목록 파일이 너무 큽니다")
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError as e:
        raise ConfigError(f"온라인 목록 JSON 형식 오류: {e}") from e
    cat = parse(data)
    tmp = cache_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(cache_path())
    cat.source = "온라인 목록"
    return cat


def is_new(tool: AiTool, seen: str | None, baseline: str) -> bool:
    return tool.added > (seen or baseline)
