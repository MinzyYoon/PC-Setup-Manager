import pytest

from pc_setup_manager.core import config as cfg
from pc_setup_manager.core.actions import Status
from pc_setup_manager.core.detection import Detection
from pc_setup_manager.core.executor import Executor
from pc_setup_manager.core.installer import (EnvInfo, InstallContext, append_install_report, build_install_plan,
                                             order_by_dependencies)
from pc_setup_manager.core.winget import WingetClient, interpret, Outcome


class FakeWinget:
    """winget 호출을 기록하고 ID별로 정한 종료 코드를 돌려준다."""

    def __init__(self, codes=None, default=0):
        self.codes = codes or {}
        self.default = default
        self.calls = []

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        if cmd[1] == "--version":
            return 0, "v1.12.0"
        if cmd[1] == "install":
            wid = cmd[cmd.index("--id") + 1]
            return self.codes.get(wid, self.default), "log line"
        return 0, ""


def make_detector(installed=()):
    class D:
        def detect(self, p):
            return Detection(True, "1.0", "C:/x") if p.key in installed else Detection(False)
    return D


@pytest.fixture
def cat(config_dir):
    return cfg.load_catalog(config_dir)


def _ctx(mode, fake, installed=(), admin=True):
    return InstallContext(mode=mode, winget=WingetClient(runner=fake), detector_factory=make_detector(installed),
                          env=EnvInfo("v1.12.0", admin), runner=fake)


def test_install_args_safe():
    args = WingetClient.install_args("Git.Git", scope="user", override="/VERYSILENT")
    assert "--silent" in args and "--no-upgrade" in args and "--exact" in args
    assert "--force" not in args and "--ignore-security-hash" not in args
    with pytest.raises(ValueError):
        WingetClient.install_args("X", override="--force")


def test_exit_codes():
    assert interpret(0).outcome is Outcome.SUCCESS
    assert interpret(-1978335212).outcome is Outcome.NOT_FOUND  # 0x8A150014 as signed int
    assert interpret(0x8A150109).outcome is Outcome.REBOOT_REQUIRED
    assert interpret(0x8A15010F).outcome is Outcome.BLOCKED_BY_POLICY
    assert interpret(0x8A150061).outcome is Outcome.ALREADY_INSTALLED
    assert interpret(0x12345).outcome is Outcome.FAILED


def test_five_result_groups_and_continue_on_failure(cat):
    fake = FakeWinget(codes={"Google.Chrome": 0x8A150108})  # Chrome 실패
    ctx = _ctx("personal", fake, installed={"7zip"})
    choices = [(cat.by_key(k), None) for k in ("chrome", "7zip", "everything", "epic", "alcapture")]
    plan = build_install_plan(choices, ctx)
    Executor().run(plan)
    got = {i.action.program.key: i.result.status for i in plan.items}
    assert got == {"chrome": Status.FAILED, "7zip": Status.ALREADY_EXISTS, "everything": Status.SUCCESS,
                   "epic": Status.NEEDS_SETUP, "alcapture": Status.MANUAL_REQUIRED}
    epic = next(i for i in plan.items if i.action.program.key == "epic")
    assert "Epic 계정 로그인" in epic.result.details["post_install"]
    alc = next(i for i in plan.items if i.action.program.key == "alcapture")
    assert alc.result.details["url"].startswith("https://")
    installed_ids = [c[c.index("--id") + 1] for c in fake.calls if c[1] == "install"]
    assert "7zip.7zip" not in installed_ids  # 기존 설치는 winget 호출도 하지 않음


def test_version_choice_selects_winget_id(cat):
    fake = FakeWinget()
    ctx = _ctx("personal", fake)
    plan = build_install_plan([(cat.by_key("visualstudio"), None), (cat.by_key("python"), "3.11"),
                               (cat.by_key("blender"), "lts-4.5")], ctx)
    Executor().run(plan)
    ids = [c[c.index("--id") + 1] for c in fake.calls if c[1] == "install"]
    assert ids == ["Microsoft.VisualStudio.2022.Community", "Python.Python.3.11", "BlenderFoundation.Blender.LTS.4.5"]
    vs_cmd = next(c for c in fake.calls if "Microsoft.VisualStudio.2022.Community" in c)
    assert "--override" in vs_cmd and any("NativeGame" in a for a in vs_cmd)


def test_reboot_flag(cat):
    fake = FakeWinget(codes={"Git.Git": 0x8A150109})
    plan = build_install_plan([(cat.by_key("git"), None)], _ctx("personal", fake))
    Executor().run(plan)
    r = plan.items[0].result
    assert r.status is Status.SUCCESS and r.needs_reboot


def test_dependency_failure_skips_dependent(cat):
    fake = FakeWinget(codes={"Microsoft.VisualStudioCode": 0x8A150108})
    plan = build_install_plan([(cat.by_key("gitlens"), None), (cat.by_key("vscode"), None)], _ctx("personal", fake))
    assert [i.action.program.key for i in plan.items] == ["vscode", "gitlens"]  # 의존 순서로 정렬
    Executor().run(plan)
    assert plan.items[1].result.status is Status.FAILED
    assert "vscode" in plan.items[1].result.message


def test_company_non_admin_does_not_try_admin_installs(cat):
    fake = FakeWinget()
    ctx = _ctx("company", fake, admin=False)
    plan = build_install_plan([(cat.by_key("chrome"), None), (cat.by_key("everything"), None)], ctx)
    Executor().run(plan)
    assert plan.items[0].result.status is Status.MANUAL_REQUIRED
    assert "IT" in plan.items[0].result.message
    assert plan.items[1].result.status is Status.SUCCESS  # 관리자 불필요 항목은 진행
    ids = [c[c.index("--id") + 1] for c in fake.calls if c[1] == "install"]
    assert ids == ["voidtools.Everything"]


def test_company_policy_block_stops_further_winget(cat):
    fake = FakeWinget(codes={"voidtools.Everything": 0x8A15010F})
    ctx = _ctx("company", fake)
    plan = build_install_plan([(cat.by_key(k), None) for k in ("everything", "notepadpp", "powertoys")], ctx)
    Executor().run(plan)
    sts = [i.result.status for i in plan.items]
    assert sts == [Status.FAILED] * 3
    assert "정책" in plan.items[1].result.message
    assert sum(1 for c in fake.calls if c[1] == "install") == 1  # 차단 후 더 시도하지 않음


def test_no_winget_falls_back_to_manual(cat):
    fake = FakeWinget()
    ctx = _ctx("personal", fake)
    ctx.env = EnvInfo(None, True)
    plan = build_install_plan([(cat.by_key("chrome"), None)], ctx)
    Executor().run(plan)
    assert plan.items[0].result.status is Status.MANUAL_REQUIRED


def test_order_by_dependencies(cat):
    order = order_by_dependencies([(cat.by_key("claudecode"), None), (cat.by_key("git"), None)])
    assert [p.key for p, _ in order] == ["git", "claudecode"]


def test_install_report_appends(tmp_path, cat):
    f = tmp_path / "INSTALL_LIST.md"
    f.write_text("# 기존 내용\n", encoding="utf-8")
    plan = build_install_plan([(cat.by_key("everything"), None)], _ctx("personal", FakeWinget()))
    Executor().run(plan)
    assert append_install_report(f, plan, "개인 PC")
    text = f.read_text(encoding="utf-8")
    assert text.startswith("# 기존 내용") and "Everything" in text and "성공" in text


def test_unverified_winget_id_is_not_auto_installed(config_dir):
    import json
    d = json.loads((config_dir / "defaults" / "programs.json").read_text(encoding="utf-8"))
    git = next(p for p in d["programs"] if p["key"] == "git")
    git["installer"]["winget_id"] = "Someone.Else"
    cat = cfg.parse_catalog(d)
    fake = FakeWinget()
    plan = build_install_plan([(cat.by_key("git"), None)], _ctx("personal", fake))
    Executor().run(plan)
    assert plan.items[0].result.status is Status.MANUAL_REQUIRED
    assert not [c for c in fake.calls if c[1] == "install"]


def test_location_args_and_validation():
    import pytest
    from pc_setup_manager.core.winget import WingetClient, check_location, program_location
    args = WingetClient.install_args("BlenderFoundation.Blender", location="D:\\Programs\\Blender")
    assert args[args.index("--location") + 1] == "D:\\Programs\\Blender"
    assert program_location("D:/Programs/", "Notepad++") == "D:\\Programs\\Notepad++"
    assert program_location("D:\\", "알캡처 (ALCapture)").startswith("D:\\")
    for bad in ("Programs", "D:\\a\"b", "\\\\server\\share", "D:\\..\\x", "D:\\a|b"):
        with pytest.raises(ValueError):
            check_location(bad)


def test_install_root_passed_to_winget(cat):
    fake = FakeWinget()
    ctx = _ctx("personal", fake)
    ctx.install_root = "D:\\Programs"
    plan = build_install_plan([(cat.by_key("everything"), None)], ctx)
    Executor().run(plan)
    call = next(c for c in fake.calls if c[1] == "install")
    assert call[call.index("--location") + 1].startswith("D:\\Programs\\")
    assert plan.items[0].result.status is Status.SUCCESS


def test_winget_already_installed_but_not_detected_is_stale_record(cat):
    """감지로는 없는데 winget이 '이미 설치됨'이면 남은 설치 기록으로 보고 안내한다 (설치됨으로 표시하지 않음)."""
    from pc_setup_manager.core.installer import STALE_RECORD_MSG
    fake = FakeWinget(codes={"Anysphere.Cursor": 0x8A150061})
    plan = build_install_plan([(cat.by_key("cursor"), None)], _ctx("personal", fake))
    Executor().run(plan)
    r = plan.items[0].result
    assert r.status is Status.MANUAL_REQUIRED and r.message == STALE_RECORD_MSG and r.details["stale_record"]
