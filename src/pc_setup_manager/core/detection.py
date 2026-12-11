"""설치된 프로그램 감지 (읽기 전용): 설치 여부, 버전, 경로.

detect 항목을 순서대로 시도하고 처음 발견된 결과를 사용한다.
- registry: Uninstall 레지스트리 키의 DisplayName 정규식 (HKLM 64/32비트, HKCU)
- command: 명령 실행 결과에서 버전 추출 (예: git --version)
- appx: Get-AppxPackage (Windows Terminal, MSIX 앱)
- vscode_extension: code --list-extensions --show-versions
- path: 경로 패턴 존재 (예: %ProgramFiles%\\Epic Games\\UE_*)
winget 기반 감지는 B단계에서 추가한다.
"""
from __future__ import annotations

import glob
import ntpath
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable

from .config import Program

IS_WINDOWS = os.name == "nt"
VERSION_RE = re.compile(r"(\d+(?:\.\d+){1,3})")


@dataclass
class Detection:
    installed: bool | None  # None = 확인 불가
    version: str = ""
    path: str = ""
    source: str = ""
    message: str = ""


@dataclass
class UninstallEntry:
    name: str
    version: str
    location: str
    icon: str
    hidden: bool = False     # SystemComponent=1 또는 제거 명령 없음 → Windows '설치된 앱'에 안 보이는 항목


def find_vscode_cli() -> str | None:
    """code 명령 위치. 같은 실행 중 VS Code를 막 설치해 PATH에 없을 때도 기본 설치 경로에서 찾는다."""
    found = shutil.which("code")
    if found:
        return found
    if IS_WINDOWS:
        for base in (os.environ.get("LOCALAPPDATA", "") + r"\Programs\Microsoft VS Code",
                     os.environ.get("ProgramFiles", "") + r"\Microsoft VS Code"):
            cand = os.path.join(base, "bin", "code.cmd")
            if os.path.isfile(cand):
                return cand
    return None


def _run(cmd: list[str], timeout: int = 15) -> tuple[int, str]:
    flags = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                            encoding="utf-8", errors="replace", creationflags=flags)
        return cp.returncode, (cp.stdout or "") + (cp.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


def read_uninstall_entries() -> list[UninstallEntry]:
    if not IS_WINDOWS:
        return []
    import winreg

    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", 0),
    ]
    out: list[UninstallEntry] = []
    for hive, sub, view in roots:
        try:
            key = winreg.OpenKey(hive, sub, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with key:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(key, name) as k:
                        def val(n: str) -> str:
                            try:
                                return str(winreg.QueryValueEx(k, n)[0])
                            except OSError:
                                return ""
                        dn = val("DisplayName")
                        if dn:
                            hidden = val("SystemComponent") == "1" or not (val("UninstallString")
                                                                          or val("QuietUninstallString"))
                            out.append(UninstallEntry(dn, val("DisplayVersion"), val("InstallLocation"),
                                                      val("DisplayIcon"), hidden))
                except OSError:
                    continue
    return out


def _registry_path(hive_name: str) -> str:
    import winreg
    hive, sub = {"user": (winreg.HKEY_CURRENT_USER, "Environment"),
                 "machine": (winreg.HKEY_LOCAL_MACHINE,
                             r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")}[hive_name]
    try:
        with winreg.OpenKey(hive, sub) as k:
            return os.path.expandvars(str(winreg.QueryValueEx(k, "Path")[0]))
    except OSError:
        return ""


def fresh_path(env_path: str | None = None, extra: list[str] | None = None) -> str:
    """명령 찾기용 PATH. 앱을 켠 뒤에 설치한 프로그램(Claude Code 등)도 찾도록, 앱 시작 때 받은 PATH에
    Windows에 지금 저장된 사용자·시스템 PATH와 winget 링크 폴더를 더한다 (읽기만 함)."""
    parts = [env_path if env_path is not None else os.environ.get("PATH", "")]
    if extra is not None:
        parts += extra
    elif IS_WINDOWS:
        parts += [_registry_path("machine"), _registry_path("user")]
        la = os.environ.get("LOCALAPPDATA")
        if la:
            parts.append(os.path.join(la, "Microsoft", "WinGet", "Links"))
        parts.append(os.path.join(os.path.expanduser("~"), ".local", "bin"))
    seen, out = set(), []
    for chunk in parts:
        for d in (chunk or "").split(os.pathsep):
            d = d.strip()
            if d and d.lower() not in seen:
                seen.add(d.lower())
                out.append(d)
    return os.pathsep.join(out)


class Detector:
    """한 번 검사할 때 레지스트리/확장 목록을 캐시해서 재사용한다."""

    def __init__(self, uninstall_entries: list[UninstallEntry] | None = None,
                 runner: Callable[[list[str]], tuple[int, str]] | None = None):
        self._entries = uninstall_entries
        self._run = runner or _run
        self._vscode_ext: dict[str, str] | None = None

    @property
    def entries(self) -> list[UninstallEntry]:
        if self._entries is None:
            self._entries = read_uninstall_entries()
        return self._entries

    def detect(self, program: Program) -> Detection:
        if not IS_WINDOWS and self._entries is None:
            return Detection(None, message="Windows가 아니라 확인 불가")
        if not program.detect:
            return Detection(None, message="확인 방법 없음")
        for probe in program.detect:
            fn = getattr(self, f"_probe_{probe.get('type')}", None)
            if fn is None:
                continue
            try:
                d = fn(probe)
            except Exception as e:  # 감지 실패가 전체 검사를 막지 않도록
                d = Detection(None, message=f"확인 오류: {e}")
            if d and d.installed:
                return d
        return Detection(False, message="설치되지 않음")

    # ---- probes ----
    def _probe_registry(self, probe: dict) -> Detection | None:
        rx = re.compile(probe["name_regex"])
        for e in self.entries:
            if rx.search(e.name):
                if e.hidden:
                    continue  # '설치된 앱'에 안 보이는 남은 기록은 설치로 보지 않음
                path = e.location or (ntpath.dirname(e.icon.split(",")[0].strip('"')) if e.icon else "")
                if IS_WINDOWS and path and not os.path.exists(path):
                    continue  # 제거 후 남은 레지스트리 기록 (폴더가 없음)
                return Detection(True, e.version, path, "registry", e.name)
        return None

    def _probe_command(self, probe: dict) -> Detection | None:
        parts = probe["command"].split()
        exe = shutil.which(parts[0], path=fresh_path())
        if not exe:
            return None
        if "WindowsApps" in exe and parts[0].lower().startswith("python"):
            return None  # Microsoft Store 실행 별칭(가짜 python.exe)은 설치로 보지 않음
        code, out = self._run([exe, *parts[1:]])
        if code != 0:
            return None
        m = VERSION_RE.search(out)
        return Detection(True, m.group(1) if m else "", exe, "command")

    def _probe_appx(self, probe: dict) -> Detection | None:
        if not IS_WINDOWS:
            return None
        ps = (f"Get-AppxPackage -Name '{probe['name']}' | Select-Object -First 1 Version,InstallLocation "
              "| ConvertTo-Json -Compress")
        code, out = self._run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
        out = out.strip()
        if code != 0 or not out.startswith("{"):
            return None
        d = json.loads(out)
        return Detection(True, d.get("Version", ""), d.get("InstallLocation", ""), "appx")

    def _probe_vscode_extension(self, probe: dict) -> Detection | None:
        if self._vscode_ext is None:
            self._vscode_ext = {}
            code_exe = find_vscode_cli()
            if code_exe:
                rc, out = self._run([code_exe, "--list-extensions", "--show-versions"])
                if rc == 0:
                    for line in out.splitlines():
                        if "@" in line:
                            ext, ver = line.strip().rsplit("@", 1)
                            self._vscode_ext[ext.lower()] = ver
        ver = self._vscode_ext.get(probe["extension_id"].lower())
        return Detection(True, ver, "", "vscode_extension") if ver else None

    def _probe_path(self, probe: dict) -> Detection | None:
        for pattern in probe.get("paths", []):
            hits = sorted(glob.glob(os.path.expandvars(pattern)))
            if hits:
                m = VERSION_RE.search(os.path.basename(hits[-1]).replace("_", "."))
                names = ", ".join(os.path.basename(h) for h in hits)
                return Detection(True, m.group(1) if m else "", hits[-1], "path", names)
        return None
