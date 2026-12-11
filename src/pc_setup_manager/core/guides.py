"""설치 후 할 일 단계별 안내 (configs/defaults/guides.json).

안내가 없는 프로그램은 programs.json의 post_install 문구를 단계로 바꾸고 '실행'/'공식 사이트' 단계를 붙인다.
동작은 정해진 종류만 지원한다: url(https만), copy(클립보드 복사), terminal(폴더에서 터미널 열기 — 명령은
실행하지 않음), launch(설치된 프로그램 실행), folder(폴더 열기). 임의 명령 실행은 하지 않는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

ACTION_TYPES = {"url", "copy", "terminal", "launch", "folder"}
DONE_FILE = "guide_done.json"


@dataclass
class Step:
    text: str
    detail: str = ""
    action: dict | None = None  # {"type", "value", "label"}


@dataclass
class Guide:
    key: str
    name: str
    steps: list[Step] = field(default_factory=list)
    custom: bool = False  # guides.json에 정의된 안내인지


def guides_file() -> Path:
    return paths.resource_dir("configs") / "defaults" / "guides.json"


def load_guides(path: Path | None = None) -> dict[str, list[dict]]:
    p = path or guides_file()
    try:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    g = data.get("guides") if isinstance(data, dict) else None
    return g if isinstance(g, dict) else {}


def placeholders(root: Path | None) -> dict[str, str]:
    """{root} 등 폴더 자리표시자 → 현재 폴더 위치. 폴더가 아직 없으면 최상위 폴더로."""
    if root is None:
        return {}
    root = Path(root)
    cand = {"root": root, "projects": root / "02_Projects", "downloads": root / "99_Temp" / "Downloads",
            "captures": root / "99_Temp" / "Captures", "recordings": root / "99_Temp" / "Recordings"}
    return {k: str(v if (k == "root" or v.is_dir()) else root) for k, v in cand.items()}


def _fill(s: str, ctx: dict[str, str]) -> str:
    for k, v in ctx.items():
        s = s.replace("{" + k + "}", v)
    return s


def _valid_action(a) -> dict | None:
    if not isinstance(a, dict) or a.get("type") not in ACTION_TYPES:
        return None
    if a["type"] == "url" and not str(a.get("value", "")).startswith("https://"):
        return None
    if a["type"] != "launch" and not str(a.get("value", "")).strip():
        return None
    return dict(a)


def build_guide(program, root: Path | None = None, data: dict | None = None) -> Guide:
    """프로그램의 설치 후 할 일 안내. data를 주지 않으면 guides.json을 읽는다."""
    data = load_guides() if data is None else data
    ctx = placeholders(root)
    ctx["official_url"] = getattr(program, "official_url", "") or ""  # 공식 사이트 (https가 아니면 버튼이 빠짐)
    raw = data.get(program.key)
    steps: list[Step] = []
    if isinstance(raw, list) and raw:
        for s in raw:
            if not isinstance(s, dict) or not str(s.get("text", "")).strip():
                continue
            a = s.get("action")
            if isinstance(a, dict):
                a = dict(a, value=_fill(str(a.get("value", "")), ctx))
            a = _valid_action(a)
            if a:
                a.setdefault("label", {"url": "열기", "copy": "복사", "terminal": "터미널 열기",
                                       "launch": "실행", "folder": "폴더 열기"}[a["type"]])
            steps.append(Step(_fill(str(s["text"]), ctx), _fill(str(s.get("detail", "")), ctx), a))
        return Guide(program.key, program.name, steps, custom=True)
    # 안내가 없으면 기본 단계: 실행 → post_install 문구 → (공식 사이트)
    steps.append(Step(f"{program.name} 실행", "처음 실행하면 초기 설정이나 로그인을 물어볼 수 있어요.",
                      {"type": "launch", "value": "", "label": "실행"}))
    for t in getattr(program, "post_install", []) or []:
        steps.append(Step(str(t)))
    url = getattr(program, "official_url", "") or ""
    if url.startswith("https://"):
        steps.append(Step("자세한 사용법은 공식 사이트에서 확인", "",
                          {"type": "url", "value": url, "label": "공식 사이트"}))
    return Guide(program.key, program.name, steps, custom=False)


def has_steps(program, data: dict | None = None) -> bool:
    data = load_guides() if data is None else data
    return bool(data.get(program.key)) or bool(getattr(program, "post_install", None))


# ---- 단계 체크 기억 (%APPDATA%\PCSetupManager\guide_done.json)
def _done_path() -> Path:
    return paths.user_data_dir() / DONE_FILE


def load_done(key: str) -> set[int]:
    try:
        d = json.loads(_done_path().read_text(encoding="utf-8"))
        return {int(x) for x in d.get(key, [])}
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def save_done(key: str, done: set[int]) -> None:
    p = _done_path()
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            d = {}
    except (OSError, ValueError):
        d = {}
    d[key] = sorted(done)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def terminal_command(folder: Path) -> list[list[str]]:
    """폴더에서 터미널을 여는 후보 명령 (앞에서부터 시도). 명령을 입력·실행하지는 않는다."""
    return [["wt.exe", "-d", str(folder)],
            ["powershell.exe", "-NoExit", "-NoLogo"]]


def open_terminal(folder: Path, runner=None) -> bool:
    """폴더에서 새 터미널 창을 연다 (Windows Terminal → PowerShell 순). 명령은 입력·실행하지 않는다."""
    import os
    import subprocess
    folder = Path(folder)
    if not folder.is_dir():
        return False
    if runner is None:
        if os.name != "nt":
            return False

        def runner(cmd, cwd):  # noqa: ANN001
            subprocess.Popen(cmd, cwd=cwd, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    for cmd in terminal_command(folder):
        try:
            runner(cmd, str(folder))
            return True
        except OSError:
            continue
    return False
