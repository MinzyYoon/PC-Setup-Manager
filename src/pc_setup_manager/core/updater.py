"""앱 안에서 업데이트 (휴대용 폴더 버전).

GitHub 저장소 main 브랜치의 앱 코드(src, configs, templates, 라이선스)만 받아 app/ 폴더를 교체한다.
- runtime/(Python, PySide6)은 건드리지 않는다. RUNTIME 값이 달라지면 전체 zip을 새로 받으라고 안내한다.
- 사용자 설정(%APPDATA%\\PCSetupManager)은 건드리지 않는다.
- 교체 전 현재 app/ 내용을 <휴대용 폴더>/backup/app_<버전>_<시각>/ 으로 옮겨 보관한다 (삭제하지 않음).
- 정해진 저장소의 https 주소만 사용하고, 받은 코드의 버전이 확인한 버전과 같을 때만 적용한다.
"""
from __future__ import annotations

import io
import re
import shutil
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from .. import RUNTIME, __version__

REPO = "MinzyYoon/PC-Setup-Manager"
BRANCH = "main"
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}"
INIT_URL = f"{RAW}/src/pc_setup_manager/__init__.py"
CHANGELOG_URL = f"{RAW}/CHANGELOG.md"
ARCHIVE_URL = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
ITEMS = ("src", "configs", "templates", "licenses", "LICENSE", "THIRD_PARTY_NOTICES.md")
MAX_ARCHIVE = 40 * 1024 * 1024


class UpdateError(Exception):
    pass


@dataclass
class UpdateInfo:
    version: str
    runtime: str
    current: str = __version__

    @property
    def newer(self) -> bool:
        return version_tuple(self.version) > version_tuple(self.current)

    @property
    def needs_full_download(self) -> bool:
        return self.runtime != RUNTIME


def version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def parse_init(text: str) -> tuple[str, str]:
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise UpdateError("버전 정보를 찾지 못했어요")
    r = re.search(r'^RUNTIME\s*=\s*"([^"]+)"', text, re.M)
    return m.group(1), (r.group(1) if r else "")


def _get(url: str, limit: int, timeout: int = 15) -> bytes:
    if not url.startswith("https://"):
        raise UpdateError("https 주소만 사용합니다")
    req = urllib.request.Request(url, headers={"User-Agent": "PCSetupManager-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - 고정된 https 주소
        data = r.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("받은 파일이 너무 커요")
    return data


def check(fetch=_get) -> UpdateInfo:
    v, rt = parse_init(fetch(INIT_URL, 64 * 1024).decode("utf-8"))
    return UpdateInfo(v, rt)


def changes_since(changelog: str, current: str = __version__, max_chars: int = 2500) -> str:
    """CHANGELOG에서 현재 버전보다 새 항목만 잘라 낸다."""
    out, keep = [], False
    for line in changelog.splitlines():
        m = re.match(r"^## \[([^\]]+)\]", line)
        if m:
            keep = version_tuple(m.group(1)) > version_tuple(current)
        if keep:
            out.append(line)
    text = "\n".join(out).strip()
    return text[:max_chars] + ("\n…" if len(text) > max_chars else "")


def fetch_changes(fetch=_get) -> str:
    try:
        return changes_since(fetch(CHANGELOG_URL, 512 * 1024).decode("utf-8"))
    except Exception:  # noqa: BLE001 - 변경 내용은 없어도 업데이트 가능
        return ""


def _extract(data: bytes, dest: Path) -> Path:
    """zip을 dest에 풀고 저장소 최상위 폴더를 돌려준다. 경로 탈출 항목이 있으면 거부."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise UpdateError("받은 파일이 올바른 zip이 아니에요") from e
    tops = set()
    for name in zf.namelist():
        pp = PurePosixPath(name)
        if pp.is_absolute() or ".." in pp.parts or ":" in name:
            raise UpdateError(f"허용되지 않는 경로: {name}")
        tops.add(pp.parts[0])
    if len(tops) != 1:
        raise UpdateError("예상과 다른 zip 구조예요")
    zf.extractall(dest)
    return dest / tops.pop()


def apply(data: bytes, app_dir: Path, expected_version: str, now: datetime | None = None) -> Path:
    """받은 저장소 zip으로 app_dir 내용을 교체한다. 백업 폴더 경로를 돌려준다."""
    app_dir = Path(app_dir)
    root = app_dir.parent
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    tmp = root / f"_update_{stamp}"
    backup = root / "backup" / f"app_{__version__}_{stamp}"
    tmp.mkdir(parents=True)
    try:
        src_root = _extract(data, tmp)
        init = src_root / "src" / "pc_setup_manager" / "__init__.py"
        if not init.is_file():
            raise UpdateError("받은 파일에 앱 코드가 없어요")
        got, _rt = parse_init(init.read_text(encoding="utf-8"))
        if got != expected_version:
            raise UpdateError(f"받은 버전({got})이 확인한 버전({expected_version})과 달라요. 잠시 후 다시 시도하세요")
        for name in ("src", "configs", "templates"):
            if not (src_root / name).is_dir():
                raise UpdateError(f"받은 파일에 {name} 폴더가 없어요")
        backup.mkdir(parents=True)
        moved: list[str] = []
        try:
            for name in ITEMS:
                cur = app_dir / name
                if cur.exists():
                    shutil.move(str(cur), str(backup / name))
                    moved.append(name)
            for name in ITEMS:
                new = src_root / name
                if new.is_dir():
                    shutil.copytree(new, app_dir / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
                elif new.is_file():
                    shutil.copy2(new, app_dir / name)
        except Exception as e:
            # 실패하면 새로 넣은 것을 치우고 백업을 되돌린다 (백업에 있는 이전 파일만 복원)
            for name in ITEMS:
                cur = app_dir / name
                if name in moved and cur.exists():
                    shutil.rmtree(cur) if cur.is_dir() else cur.unlink()
            for name in moved:
                shutil.move(str(backup / name), str(app_dir / name))
            raise UpdateError(f"파일 교체 실패, 이전 상태로 되돌렸어요: {e}") from e
        ver_file = root / "VERSION.txt"
        if ver_file.is_file():
            ver_file.write_text(f"{expected_version}\n", encoding="utf-8")
        return backup
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
