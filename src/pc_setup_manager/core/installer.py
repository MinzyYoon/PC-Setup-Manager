"""프로그램 설치 작업.

설치 방식(install_type)과 실행 수단(installer.method)을 따로 본다.
- AUTO      + winget/vscode_extension → 설치 성공 시 SUCCESS
- SEMI_AUTO + winget                  → 설치 성공 시 NEEDS_SETUP (로그인/라이선스/설정 체크리스트)
- MANUAL    + manual                  → 실행하지 않고 MANUAL_REQUIRED (공식 링크 + 가이드)

회사 모드:
- 관리자 그룹이 아니면 requires_admin 항목은 실행하지 않고 "IT 요청 필요"로 안내
- 정책 차단이 한 번 감지되면 이후 winget 설치는 실행하지 않음 (우회 시도 없음)
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .actions import Action, ActionResult, Check, Plan, Status
from .config import Program
from .detection import Detection, Detector, find_vscode_cli
from .winget import Outcome, WingetClient, default_runner, program_location

IS_WINDOWS = os.name == "nt"
FAIL_STATES = (Status.FAILED, Status.MANUAL_REQUIRED, Status.CANCELLED)
ADMIN_SID = "S-1-5-32-544"


STALE_RECORD_MSG = ("설치 기록만 남아 있어 winget이 건너뜀. 실제로 없다면 Windows '설치된 앱'에서 이 항목을 제거한 뒤 "
                    "다시 설치하거나, 공식 페이지에서 직접 설치하세요")


@dataclass
class EnvInfo:
    winget_version: str | None
    is_admin_member: bool | None  # 관리자 그룹 소속 (UAC 승격 가능 여부)


def probe_environment(winget: WingetClient, runner=default_runner) -> EnvInfo:
    wv = winget.version()
    admin = None
    if IS_WINDOWS:
        code, out = runner(["whoami", "/groups"], 30)
        admin = (ADMIN_SID in out) if code == 0 else None
    return EnvInfo(wv, admin)


@dataclass
class InstallContext:
    mode: str
    winget: WingetClient = field(default_factory=WingetClient)
    known: dict[str, Detection] = field(default_factory=dict)  # 화면에서 이미 검사한 결과
    results: dict[str, Status] = field(default_factory=dict)   # 이번 실행 결과 (의존성 판단용)
    detector_factory: type = Detector
    env: EnvInfo | None = None
    policy_blocked: str = ""
    runner: object = default_runner
    install_root: str | None = None  # 프로그램 설치 위치 (None = 각 프로그램 기본 위치). 지원하는 설치 파일만 따름

    def ensure_env(self) -> EnvInfo:
        if self.env is None:
            self.env = probe_environment(self.winget, self.runner)
        return self.env

    def detect(self, program: Program) -> Detection:
        return self.detector_factory().detect(program)


TYPE_TEXT = {"AUTO": "자동 설치", "SEMI_AUTO": "자동 설치 후 추가 설정", "MANUAL": "수동 설치 안내"}


class InstallProgram(Action):
    category = "program"

    def __init__(self, program: Program, version_key: str | None, ctx: InstallContext):
        self.program = program
        self.version_key = version_key
        self.ctx = ctx

    @property
    def id(self) -> str:
        return f"program:{self.program.key}"

    @property
    def winget_id(self) -> str | None:
        return self.program.winget_id_for(self.version_key)

    def version_label(self) -> str:
        for v in self.program.versions:
            if v.key == (self.version_key or self.program.default_version):
                return v.label
        return ""

    def describe(self) -> str:
        p = self.program
        how = TYPE_TEXT[p.install_type]
        method = p.installer.get("method")
        target = self.winget_id if method == "winget" else p.installer.get("extension_id", "")
        ver = f" [{self.version_label()}]" if p.versions else ""
        return f"{how}: {p.name}{ver}" + (f" ({target})" if target else "")

    def _blocked_reason(self) -> str:
        p = self.ctx
        prog = self.program
        if p.mode == "company" and prog.requires_admin and p.env and p.env.is_admin_member is False:
            return "관리자 권한 필요: IT 부서에 설치 요청"
        return ""

    def check(self) -> tuple[Check, str]:
        d = self.ctx.known.get(self.program.key)
        if d and d.installed:
            return Check.DONE, f"기존 설치됨 {d.version}".strip()
        if self.program.install_type == "MANUAL":
            return Check.TODO, "수동 설치 안내"
        reason = self._blocked_reason()
        if reason:
            return Check.TODO, reason
        if self.program.installer.get("method") == "winget" and not self.program.package_verified:
            return Check.TODO, "winget ID 미검증: 자동 설치하지 않고 수동 안내"
        return Check.TODO, TYPE_TEXT[self.program.install_type]

    # ------------------------------------------------------------------
    def _result(self, status: Status, msg: str, **details) -> ActionResult:
        p = self.program
        base = {"url": p.official_url, "post_install": p.post_install, "install_type": p.install_type,
                "version_choice": self.version_label()}
        base.update(details)
        reboot = base.pop("needs_reboot", False)
        self.ctx.results[p.key] = status
        return ActionResult(status, msg, needs_reboot=reboot, details=base)

    def _check_dependencies(self) -> str:
        for dep in self.program.depends_on:
            st = self.ctx.results.get(dep)
            if st in FAIL_STATES:
                return f"먼저 필요한 프로그램({dep})이 설치되지 않음"
        return ""

    def apply(self) -> ActionResult:
        p = self.program
        dep_problem = self._check_dependencies()

        det = self.ctx.detect(p)
        if det.installed:
            return self._result(Status.ALREADY_EXISTS, f"기존 설치됨 {det.version}".strip(),
                                version=det.version, path=det.path)

        if p.install_type == "MANUAL" or p.installer.get("method") == "manual":
            return self._result(Status.MANUAL_REQUIRED, "공식 페이지에서 직접 설치하세요")

        if dep_problem:
            return self._result(Status.FAILED, dep_problem)

        env = self.ctx.ensure_env()
        reason = self._blocked_reason()
        if reason:
            return self._result(Status.MANUAL_REQUIRED, reason)

        method = p.installer.get("method")
        if method == "vscode_extension":
            return self._install_vscode_extension()

        if not p.package_verified:
            return self._result(Status.MANUAL_REQUIRED,
                                "winget ID가 검증되지 않아 자동 설치하지 않음 (프로그램 관리에서 검증 가능)")
        if self.ctx.policy_blocked:
            return self._result(Status.FAILED, f"정책 차단이 감지되어 실행하지 않음 ({self.ctx.policy_blocked})")
        if not env.winget_version:
            return self._result(Status.MANUAL_REQUIRED, "winget을 사용할 수 없음: 공식 페이지에서 설치하세요")
        wid = self.winget_id
        if not wid:
            return self._result(Status.FAILED, "winget ID가 설정되지 않음")

        loc = program_location(self.ctx.install_root, p.name) if self.ctx.install_root else None
        code, info, out = self.ctx.winget.install(wid, scope=p.installer.get("scope"),
                                                  override=p.installer.get("override"), location=loc)
        tail = "\n".join(out.strip().splitlines()[-5:])
        if info.outcome in (Outcome.SUCCESS, Outcome.REBOOT_REQUIRED):
            after = self.ctx.detect(p)
            reboot = info.outcome is Outcome.REBOOT_REQUIRED
            st = Status.NEEDS_SETUP if p.install_type == "SEMI_AUTO" else Status.SUCCESS
            msg = "설치 완료" + (" · 재부팅 필요" if reboot else "")
            if loc and after.path and not after.path.lower().startswith(loc.lower()):
                msg += " · 지정한 위치를 지원하지 않아 기본 위치에 설치됨"
            if st is Status.NEEDS_SETUP:
                msg += " · 추가 설정 필요"
            return self._result(st, msg, needs_reboot=reboot, version=after.version, path=after.path,
                                exit_code=code, winget_id=wid)
        if info.outcome is Outcome.ALREADY_INSTALLED:
            # 앞에서 감지했을 때는 없었는데 winget은 '이미 설치됨'이라고 하는 경우:
            # 프로그램 파일은 지워졌는데 Windows 설치 기록만 남아 있을 가능성이 크다.
            return self._result(Status.MANUAL_REQUIRED, STALE_RECORD_MSG, exit_code=code, winget_id=wid,
                                stale_record=True)
        if info.outcome is Outcome.BLOCKED_BY_POLICY:
            if self.ctx.mode == "company":
                self.ctx.policy_blocked = info.message
            return self._result(Status.FAILED, f"정책 차단: {info.message}", exit_code=code, output=tail)
        return self._result(Status.FAILED, info.message, exit_code=code, output=tail, winget_id=wid,
                            retry_later=info.outcome is Outcome.RETRY_LATER)

    def _install_vscode_extension(self) -> ActionResult:
        ext = self.program.installer.get("extension_id", "")
        code_exe = find_vscode_cli()
        if not code_exe:
            return self._result(Status.FAILED, "VS Code(code 명령)를 찾을 수 없음. VS Code 설치 후 다시 시도")
        rc, out = self.ctx.runner([code_exe, "--install-extension", ext], 600)
        if rc == 0:
            return self._result(Status.SUCCESS, "확장 설치 완료")
        from . import elevation
        hint = (" · 관리자 권한으로 실행 중이면 VS Code 확장이 설치되지 않을 수 있어요. 앱을 일반으로 다시 열고 재시도하세요"
                if elevation.is_elevated() else "")
        return self._result(Status.FAILED, f"확장 설치 실패 ({rc}){hint}", output=out[-400:])


def order_by_dependencies(choices: list[tuple[Program, str | None]]) -> list[tuple[Program, str | None]]:
    keys = {p.key for p, _ in choices}
    done: set[str] = set()
    out: list[tuple[Program, str | None]] = []
    pending = list(choices)
    while pending:
        progressed = False
        for item in list(pending):
            p = item[0]
            if all(d in done or d not in keys for d in p.depends_on):
                out.append(item)
                done.add(p.key)
                pending.remove(item)
                progressed = True
        if not progressed:  # 순환 의존성: 남은 순서대로
            out.extend(pending)
            break
    return out


def build_install_plan(choices: list[tuple[Program, str | None]], ctx: InstallContext) -> Plan:
    actions = [InstallProgram(p, v, ctx) for p, v in order_by_dependencies(choices)]
    return Plan.of(f"프로그램 {len(actions)}개 설치", actions).refresh()


def append_install_report(install_list: Path, plan: Plan, mode_name: str) -> bool:
    """INSTALL_LIST.md 끝에 이번 결과를 새 섹션으로 추가한다 (기존 내용은 그대로)."""
    rows = [i for i in plan.items if i.action.category == "program" and i.result]
    if not rows or not install_list.parent.is_dir():
        return False
    from .actions import STATUS_LABEL
    lines = [f"\n## {datetime.now():%Y-%m-%d %H:%M} 설치 결과 ({mode_name})\n",
             "| 프로그램 | 결과 | 버전 | 비고 |", "|---|---|---|---|"]
    for i in rows:
        r = i.result
        label = "기존 설치됨" if r.status is Status.ALREADY_EXISTS else STATUS_LABEL[r.status]
        if r.needs_reboot:
            label += " (재부팅 필요)"
        lines.append(f"| {i.action.program.name} | {label} | {r.details.get('version', '')} | {r.message} |")
    with open(install_list, "a", encoding="utf-8") as f:  # 추가 모드: 기존 내용 보존
        f.write("\n".join(lines) + "\n")
    return True


def open_url(url: str) -> None:
    if IS_WINDOWS:
        os.startfile(url)  # noqa: S606 - 공식 다운로드 페이지 열기
    else:
        subprocess.Popen(["xdg-open", url])
