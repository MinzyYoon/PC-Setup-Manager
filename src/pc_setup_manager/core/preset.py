"""설치 구성(모드, 드라이브, 연도, 프로그램 선택, 버전) 저장 및 불러오기."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .config import MODES, ConfigError

PRESET_SCHEMA = 1


@dataclass
class ProgramChoice:
    selected: bool = False
    version: str | None = None


@dataclass
class SetupPreset:
    mode: str = "personal"
    drive: str | None = None  # 예: "D:\\"
    year: int = field(default_factory=lambda: datetime.now().year)
    test_root: str | None = None  # 테스트 경로를 쓴 경우
    use_year: bool = True  # False면 연도 폴더 대신 root_name 폴더 사용
    root_name: str = "Workspace"
    programs: dict[str, ProgramChoice] = field(default_factory=dict)
    saved_at: str = ""
    # 폴더 구조와 프로그램 설치 위치 (v0.3.45부터. 없으면 지금 설정 유지)
    folder_preset: str = ""        # 폴더 구조 프리셋 키 (예: standard, pc_minzy)
    folder_preset_name: str = ""
    folders: list[str] = field(default_factory=list)   # 다른 PC에 프리셋이 없을 때 쓸 실제 폴더 목록
    library: dict = field(default_factory=dict)
    install_root: str = ""
    schema: int = PRESET_SCHEMA

    def to_json(self) -> str:
        d = asdict(self)
        return json.dumps(d, ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, d: dict) -> "SetupPreset":
        if d.get("schema") != PRESET_SCHEMA:
            raise ConfigError("지원하지 않는 설치 구성 파일 버전입니다")
        if d.get("mode") not in MODES:
            raise ConfigError("설치 구성 파일의 mode 값이 잘못되었습니다")
        progs = {k: ProgramChoice(bool(v.get("selected")), v.get("version"))
                 for k, v in d.get("programs", {}).items()}
        return cls(mode=d["mode"], drive=d.get("drive"), year=int(d.get("year", datetime.now().year)),
                   test_root=d.get("test_root"), use_year=bool(d.get("use_year", True)),
                   root_name=str(d.get("root_name", "Workspace")), programs=progs, saved_at=d.get("saved_at", ""),
                   folder_preset=str(d.get("folder_preset") or ""), folder_preset_name=str(d.get("folder_preset_name") or ""),
                   folders=[str(x) for x in d.get("folders") or []], library=dict(d.get("library") or {}),
                   install_root=str(d.get("install_root") or ""))


def save_preset(preset: SetupPreset, path: Path) -> Path:
    """새 파일로만 저장한다. 같은 이름이 있으면 FileExistsError."""
    preset.saved_at = datetime.now().isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as f:  # 'x' = 이미 있으면 실패 (덮어쓰기 방지)
        f.write(preset.to_json())
    return path


def load_preset(path: Path) -> SetupPreset:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"설치 구성 파일 JSON 오류: {e.msg}") from e
    return SetupPreset.from_dict(d)


def default_preset_name(mode: str) -> str:
    return f"setup_{mode}_{datetime.now():%Y%m%d_%H%M%S}.json"
