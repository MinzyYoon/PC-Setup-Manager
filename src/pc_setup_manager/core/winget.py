"""winget 실행과 종료 코드 해석.

- 출력 텍스트는 시스템 언어에 따라 달라지므로 판단은 종료 코드로만 한다.
- 보안 우회 옵션(--force, --ignore-security-hash, --ignore-local-archive-malware-scan)은 사용하지 않는다.
- 종료 코드 출처: microsoft/winget-cli doc/windows/package-manager/winget/returnCodes.md
"""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from enum import Enum
from typing import Callable

IS_WINDOWS = os.name == "nt"
FORBIDDEN_ARGS = {"--force", "--ignore-security-hash", "--ignore-local-archive-malware-scan"}
COMMON_ARGS = ["--accept-source-agreements", "--disable-interactivity"]

Runner = Callable[[list[str], int], tuple[int, str]]


class Outcome(str, Enum):
    SUCCESS = "SUCCESS"
    ALREADY_INSTALLED = "ALREADY_INSTALLED"
    REBOOT_REQUIRED = "REBOOT_REQUIRED"   # 설치는 됐고 재부팅 필요
    NOT_FOUND = "NOT_FOUND"
    BLOCKED_BY_POLICY = "BLOCKED_BY_POLICY"
    NEEDS_ADMIN = "NEEDS_ADMIN"
    CANCELLED = "CANCELLED"
    RETRY_LATER = "RETRY_LATER"           # 다른 설치 진행 중, 앱 사용 중 등
    FAILED = "FAILED"


@dataclass(frozen=True)
class CodeInfo:
    outcome: Outcome
    message: str


CODES: dict[int, CodeInfo] = {
    0x0: CodeInfo(Outcome.SUCCESS, "성공"),
    0x8A150014: CodeInfo(Outcome.NOT_FOUND, "패키지를 찾을 수 없음"),
    0x8A150016: CodeInfo(Outcome.FAILED, "여러 패키지가 검색됨 (ID 확인 필요)"),
    0x8A150010: CodeInfo(Outcome.FAILED, "이 PC에 맞는 설치 파일이 없음"),
    0x8A150011: CodeInfo(Outcome.FAILED, "설치 파일 해시 불일치 (보안상 설치 중단)"),
    0x8A15002D: CodeInfo(Outcome.FAILED, "설치 파일 보안 검사 실패"),
    0x8A150008: CodeInfo(Outcome.FAILED, "설치 파일 다운로드 실패"),
    0x8A150019: CodeInfo(Outcome.NEEDS_ADMIN, "관리자 권한이 필요함"),
    0x8A15001B: CodeInfo(Outcome.BLOCKED_BY_POLICY, "Microsoft Store가 정책으로 차단됨"),
    0x8A15001C: CodeInfo(Outcome.BLOCKED_BY_POLICY, "Microsoft Store 앱이 정책으로 차단됨"),
    0x8A15003A: CodeInfo(Outcome.BLOCKED_BY_POLICY, "그룹 정책으로 차단됨"),
    0x8A150041: CodeInfo(Outcome.FAILED, "패키지 약관 미동의"),
    0x8A150046: CodeInfo(Outcome.FAILED, "소스 약관 미동의"),
    0x8A150056: CodeInfo(Outcome.FAILED, "관리자 권한으로는 설치할 수 없는 프로그램"),
    0x8A15007D: CodeInfo(Outcome.FAILED, "관리자 권한으로 실행 중이라 설치할 수 없음 (사용자 전용 프로그램). "
                                         "앱을 일반으로 다시 열고 이 항목만 설치하세요"),
    0x8A150006: CodeInfo(Outcome.FAILED, "설치 프로그램 실행 실패. 잠시 후 재시도하거나 공식 사이트에서 설치하세요"),
    0x8A15002B: CodeInfo(Outcome.ALREADY_INSTALLED, "이미 최신 버전이 설치됨"),
    0x8A150061: CodeInfo(Outcome.ALREADY_INSTALLED, "이미 설치됨"),
    0x8A150101: CodeInfo(Outcome.RETRY_LATER, "프로그램이 실행 중임. 종료 후 다시 시도"),
    0x8A150102: CodeInfo(Outcome.RETRY_LATER, "다른 설치가 진행 중임"),
    0x8A150103: CodeInfo(Outcome.RETRY_LATER, "파일이 사용 중임"),
    0x8A150104: CodeInfo(Outcome.FAILED, "필요한 구성 요소가 없음"),
    0x8A150105: CodeInfo(Outcome.FAILED, "디스크 공간 부족"),
    0x8A150106: CodeInfo(Outcome.RETRY_LATER, "메모리 부족"),
    0x8A150107: CodeInfo(Outcome.RETRY_LATER, "네트워크 연결 필요"),
    0x8A150108: CodeInfo(Outcome.FAILED, "설치 중 오류 (제조사 지원 필요)"),
    0x8A150109: CodeInfo(Outcome.REBOOT_REQUIRED, "재부팅하면 설치가 완료됨"),
    0x8A15010A: CodeInfo(Outcome.FAILED, "재부팅 후 다시 설치해야 함"),
    0x8A15010B: CodeInfo(Outcome.REBOOT_REQUIRED, "설치 완료를 위해 재부팅 예정"),
    0x8A15010C: CodeInfo(Outcome.CANCELLED, "사용자가 설치를 취소함 (UAC 거부 포함)"),
    0x8A15010D: CodeInfo(Outcome.ALREADY_INSTALLED, "다른 버전이 이미 설치됨"),
    0x8A15010E: CodeInfo(Outcome.ALREADY_INSTALLED, "더 높은 버전이 이미 설치됨"),
    0x8A15010F: CodeInfo(Outcome.BLOCKED_BY_POLICY, "조직 정책으로 설치가 차단됨. 관리자에게 문의"),
    0x8A150110: CodeInfo(Outcome.FAILED, "의존 패키지 설치 실패"),
    0x8A150111: CodeInfo(Outcome.RETRY_LATER, "다른 프로그램이 사용 중임"),
    0x8A150113: CodeInfo(Outcome.FAILED, "이 시스템에서 지원하지 않음"),
    0x8A150115: CodeInfo(Outcome.FAILED, "설치 프로그램 자체 오류"),
    1223: CodeInfo(Outcome.CANCELLED, "사용자가 UAC 권한 요청을 거부함"),  # ERROR_CANCELLED
}


def normalize_code(code: int) -> int:
    return code & 0xFFFFFFFF


def interpret(code: int) -> CodeInfo:
    c = normalize_code(code)
    return CODES.get(c, CodeInfo(Outcome.FAILED, f"알 수 없는 오류 (0x{c:08X})"))


# 설치 진행률을 받을 함수 (UI가 설정). None이면 진행률을 읽지 않는다. 값: 0~100 또는 None(알 수 없음)
progress_hook = None

_SIZE_RE = re.compile(r"([\d.]+)\s*(KB|MB|GB)\s*/\s*([\d.]+)\s*(KB|MB|GB)", re.I)
_PCT_RE = re.compile(r"(?<![\d.])(\d{1,3})\s*%")
_UNIT = {"KB": 1, "MB": 1024, "GB": 1024 * 1024}


def parse_progress(line: str) -> int | None:
    """winget 출력 한 줄에서 다운로드 진행률(%)을 읽는다. 예: '██▌  12.5 MB / 50.0 MB', '45%'."""
    m = _SIZE_RE.search(line)
    if m:
        done = float(m.group(1)) * _UNIT[m.group(2).upper()]
        total = float(m.group(3)) * _UNIT[m.group(4).upper()]
        if total > 0:
            return max(0, min(100, int(done * 100 / total)))
    m = _PCT_RE.search(line)
    if m and int(m.group(1)) <= 100:
        return int(m.group(1))
    return None


def _stream_runner(cmd: list[str], timeout: int, hook, flags: int) -> tuple[int, str]:
    """출력을 읽으면서 진행률을 hook에 알린다 (winget은 \r로 진행 막대를 갱신)."""
    import threading
    import time as _time
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=flags)
    out: list[str] = []
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    start = _time.monotonic()
    try:
        for line in proc.stdout:  # 텍스트 모드는 \r도 줄 끝으로 본다
            out.append(line)
            pct = parse_progress(line)
            if pct is not None:
                hook(pct)
        proc.wait()
    finally:
        timer.cancel()
    if _time.monotonic() - start >= timeout:
        return -3, f"{timeout}초 안에 끝나지 않음"
    text = "".join(out)
    # 진행 막대 줄은 로그에서 줄인다
    text = "\n".join(x for x in text.splitlines() if parse_progress(x) is None or len(x) < 8)
    return proc.returncode, text


def default_runner(cmd: list[str], timeout: int) -> tuple[int, str]:
    flags = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW
    hook = progress_hook
    if hook is not None and "install" in cmd[1:2]:
        try:
            return _stream_runner(cmd, timeout, hook, flags)
        except FileNotFoundError:
            return -2, "winget을 찾을 수 없음"
        except OSError as e:
            return -1, str(e)
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                            encoding="utf-8", errors="replace", creationflags=flags)
        return cp.returncode, (cp.stdout or "") + (cp.stderr or "")
    except FileNotFoundError:
        return -2, "winget을 찾을 수 없음"
    except subprocess.TimeoutExpired:
        return -3, f"{timeout}초 안에 끝나지 않음"
    except OSError as e:
        return -1, str(e)


@dataclass
class SearchHit:
    name: str
    id: str
    version: str


SEARCH_QUERY_RE = re.compile(r"^[\w .+#&'()-]{1,60}$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*\.[A-Za-z0-9._+-]+$")
_URL_IN_TEXT = re.compile(r"https://[^\s\"'<>]+")


def _disp_width(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _slice_by_width(line: str, starts: list[int]) -> list[str]:
    """화면 폭(한글 2칸) 기준 열 시작 위치로 한 줄을 자른다."""
    cols = [""] * len(starts)
    pos, col = 0, 0
    for ch in line:
        while col + 1 < len(starts) and pos >= starts[col + 1]:
            col += 1
        cols[col] += ch
        pos += _disp_width(ch)
    return [c.strip() for c in cols]


def _char_before(line: str, pos: int) -> str:
    """화면 폭 기준 pos 바로 앞 글자 (없으면 공백)."""
    w = 0
    for ch in line:
        nxt = w + _disp_width(ch)
        if nxt >= pos:
            return ch if nxt == pos else ch  # 넓은 글자가 걸쳐 있으면 그 글자
        w = nxt
    return " "


def parse_tables(out: str) -> list[tuple[list[int], list[list[str]]]]:
    """winget 표 출력 파싱 (언어 무관). '-----' 줄 바로 위를 머리글로 보고 열 위치를 구한다.
    머리글 이름에 공백이 있는 경우(예: '사용 가능')는 데이터가 그 위치를 가로지르면 같은 열로 합친다.
    반환: [(열 시작 위치, 행 목록)] — 출력에 표가 여러 개면 모두."""
    lines = [ln.split("\r")[-1].rstrip() for ln in out.split("\n")]
    dash = [i for i, ln in enumerate(lines) if i > 0 and ln and set(ln) == {"-"}]
    tables = []
    for n, i in enumerate(dash):
        starts, pos, prev_space = [], 0, True
        for ch in lines[i - 1]:
            if ch != " " and prev_space:
                starts.append(pos)
            prev_space = ch == " "
            pos += _disp_width(ch)
        end = dash[n + 1] - 1 if n + 1 < len(dash) else len(lines)
        raw = [ln for ln in lines[i + 1:end] if ln.strip()]
        rows_for_check = [ln for ln in raw if len(ln) > 1]
        starts = [s for k, s in enumerate(starts)
                  if k == 0 or all(_char_before(ln, s) == " " for ln in rows_for_check if _width(ln) > s)]
        tables.append((starts, [_slice_by_width(ln, starts) for ln in raw]))
    return tables


def _width(line: str) -> int:
    return sum(_disp_width(ch) for ch in line)


def _valid_id(pid: str) -> bool:
    return bool(_ID_RE.match(pid.rstrip("…"))) and len(pid) <= 128


def parse_search(out: str) -> list[SearchHit]:
    """`winget search` 표 출력 파싱."""
    tables = parse_tables(out)
    if not tables:
        return []
    hits = []
    for cols in tables[0][1]:
        if len(cols) < 3:
            continue
        name, pid, ver = cols[0], cols[1], cols[2]
        if not _ID_RE.match(pid) or len(pid) > 128:
            continue
        hits.append(SearchHit(name, pid, ver))
    return hits


@dataclass
class ListedPackage:
    name: str
    id: str
    version: str
    available: str  # 빈 값이면 최신


def parse_list(out: str) -> list[ListedPackage]:
    """`winget list --source winget` 출력 파싱.
    열: 이름, ID, 버전, [사용 가능], 원본 — '사용 가능' 열은 업데이트가 하나라도 있을 때만 나온다."""
    out_rows = []
    for starts, rows in parse_tables(out):
        has_avail = len(starts) >= 5
        for cols in rows:
            if len(cols) < 3 or not _valid_id(cols[1]):
                continue
            avail = cols[3] if has_avail and len(cols) >= 5 else ""
            out_rows.append(ListedPackage(cols[0], cols[1], cols[2], avail))
    return out_rows


def match_listed(listed: list[ListedPackage], package_id: str) -> ListedPackage | None:
    """ID로 찾기. 화면 폭 때문에 '…'로 잘린 ID는 앞부분으로 비교한다."""
    want = package_id.lower()
    alias = {want, want + ".exe"}  # 예: Google.Chrome을 다른 방식으로 설치하면 Google.Chrome.EXE로 보임
    for item in listed:
        pid = item.id.lower()
        if pid in alias or (pid.endswith("…") and want.startswith(pid[:-1])):
            return item
    return None


def homepage_from_show(out: str) -> str | None:
    """`winget show` 출력에서 홈페이지(없으면 첫 https 주소)를 찾는다."""
    first = None
    for ln in out.splitlines():
        m = _URL_IN_TEXT.search(ln)
        if not m:
            continue
        url = m.group(0).rstrip(".,)")
        if first is None:
            first = url
        if re.match(r"^\s*(Homepage|홈페이지|Publisher Url|게시자 URL)\s*:", ln, re.I):
            return url
    return first


_LOCATION_RE = re.compile(r"^[A-Za-z]:\\[^\"<>|?*\x00-\x1f]{0,180}$")


def check_location(path: str) -> str:
    """프로그램 설치 경로 검증: 드라이브 문자로 시작하는 절대 경로, 따옴표·특수 문자 금지."""
    p = path.strip().replace("/", "\\")
    if not _LOCATION_RE.match(p) or ".." in p.split("\\"):
        raise ValueError(f"설치 위치가 올바르지 않습니다: {path}")
    return p.rstrip("\\") if len(p) > 3 else p


def program_location(root: str, name: str) -> str:
    """설치 위치 아래 프로그램별 폴더 (예: D:\\Programs\\Blender)."""
    safe = re.sub(r"[^\w .+-]", "", name).strip().rstrip(".") or "Program"
    return check_location(check_location(root).rstrip("\\") + "\\" + safe[:60])


class WingetClient:
    def __init__(self, runner: Runner | None = None, exe: str = "winget"):
        self.run = runner or default_runner
        self.exe = exe

    def version(self) -> str | None:
        code, out = self.run([self.exe, "--version"], 30)
        return out.strip() if code == 0 and out.strip() else None

    def is_installed(self, package_id: str) -> bool | None:
        code, _ = self.run([self.exe, "list", "--id", package_id, "--exact", *COMMON_ARGS], 120)
        c = normalize_code(code)
        if c == 0:
            return True
        if c == 0x8A150014:
            return False
        return None

    def list_installed(self) -> list[ListedPackage] | None:
        """winget 원본과 연결된 설치 프로그램 목록과 새 버전 (읽기 전용). 실패하면 None."""
        code, out = self.run([self.exe, "list", "--source", "winget", *COMMON_ARGS], 180)
        c = normalize_code(code)
        if c == 0x8A150014:
            return []
        if c != 0:
            return None
        return parse_list(out)

    def show(self, package_id: str) -> tuple[bool, str]:
        """패키지 조회만 (설치하지 않음)."""
        code, out = self.run([self.exe, "show", "--id", package_id, "--exact", "--source", "winget", *COMMON_ARGS], 120)
        return normalize_code(code) == 0, out

    def search(self, query: str, count: int = 40) -> tuple[list[SearchHit], str]:
        """이름으로 winget 공식 소스 검색 (조회만). 반환: (결과, 오류 메시지)."""
        query = query.strip()
        if not SEARCH_QUERY_RE.match(query):
            return [], "검색어는 60자 이내의 글자·숫자·공백·일부 기호만 사용할 수 있습니다"
        code, out = self.run([self.exe, "search", "--query", query, "--source", "winget",
                              "--count", str(count), *COMMON_ARGS], 120)
        c = normalize_code(code)
        if c == 0x8A150014 or "No package found" in out:
            return [], ""
        if c != 0:
            return [], interpret(code).message if code >= 0 else out.strip()
        return parse_search(out), ""

    @staticmethod
    def install_args(package_id: str, scope: str | None = None, override: str | None = None,
                     version: str | None = None, location: str | None = None) -> list[str]:
        args = ["install", "--id", package_id, "--exact", "--source", "winget", "--silent", "--no-upgrade",
                "--accept-package-agreements", *COMMON_ARGS]
        if scope in ("user", "machine"):
            args += ["--scope", scope]
        if version:
            args += ["--version", version]
        if override:
            args += ["--override", override]
        if location:
            args += ["--location", check_location(location)]
        bad = FORBIDDEN_ARGS.intersection(args)
        if bad:
            raise ValueError(f"허용하지 않는 옵션: {bad}")
        return args

    def install(self, package_id: str, scope: str | None = None, override: str | None = None,
                version: str | None = None, timeout: int = 3600,
                location: str | None = None) -> tuple[int, CodeInfo, str]:
        code, out = self.run([self.exe, *self.install_args(package_id, scope, override, version, location)], timeout)
        if code in (-1, -2, -3):
            return code, CodeInfo(Outcome.FAILED, out), out
        return code, interpret(code), out
