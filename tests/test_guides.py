"""설치 후 할 일 안내 (core/guides.py, GuideDialog, 설치 창 연결)."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from pc_setup_manager.core import guides

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "configs" / "defaults" / "guides.json").read_text(encoding="utf-8"))["guides"]


def _prog(key="claudecode", post=(), url="https://example.com"):
    return SimpleNamespace(key=key, name=key.title(), post_install=list(post), official_url=url)


def test_guides_json_valid_and_keys_exist():
    progs = json.loads((ROOT / "configs" / "defaults" / "programs.json").read_text(encoding="utf-8"))
    keys = {p["key"] for p in progs["programs"]}
    g = DATA
    assert g and set(g) == keys  # 기본 목록의 모든 프로그램에 안내가 있음
    for key, steps in g.items():
        assert steps, key
        for s in steps:
            assert s["text"].strip()
            a = s.get("action")
            if a:
                assert a["type"] in guides.ACTION_TYPES, (key, a)
                if a["type"] == "url":
                    assert a["value"].startswith("https://") or a["value"] == "{official_url}", (key, a)


def test_build_guide_fills_placeholders(tmp_path):
    (tmp_path / "02_Projects").mkdir()
    g = guides.build_guide(_prog("claudecode"), tmp_path, DATA)
    assert g.custom and len(g.steps) >= 3
    term = [s.action for s in g.steps if s.action and s.action["type"] == "terminal"][0]
    assert term["value"] == str(tmp_path / "02_Projects")
    assert all("{" not in (s.action or {}).get("value", "") for s in g.steps)


def test_placeholder_missing_folder_falls_back_to_root(tmp_path):
    ctx = guides.placeholders(tmp_path)
    assert ctx["projects"] == str(tmp_path) and ctx["root"] == str(tmp_path)


def test_fallback_from_post_install():
    g = guides.build_guide(_prog("xyz", post=["로그인", "플러그인 설치"]), None, {})
    assert not g.custom
    assert [s.text for s in g.steps][1:3] == ["로그인", "플러그인 설치"]
    assert g.steps[0].action["type"] == "launch" and g.steps[-1].action["type"] == "url"
    assert guides.has_steps(_prog("xyz", post=["a"]), {}) and not guides.has_steps(_prog("xyz"), {})


def test_invalid_actions_dropped():
    data = {"k": [{"text": "a", "action": {"type": "url", "value": "http://insecure"}},
                  {"text": "b", "action": {"type": "shell", "value": "del *"}},
                  {"text": "", "action": None}]}
    g = guides.build_guide(_prog("k"), None, data)
    assert [s.text for s in g.steps] == ["a", "b"] and all(s.action is None for s in g.steps)


def test_done_saved():
    guides.save_done("git", {0, 2})
    assert guides.load_done("git") == {0, 2}
    guides.save_done("cursor", {1})
    assert guides.load_done("git") == {0, 2} and guides.load_done("nope") == set()


def test_open_terminal_never_runs_commands(tmp_path):
    calls = []
    assert guides.open_terminal(tmp_path, runner=lambda c, cwd: calls.append((c, cwd)))
    cmd, cwd = calls[0]
    assert cwd == str(tmp_path) and "claude" not in " ".join(cmd)
    assert not guides.open_terminal(tmp_path / "missing", runner=lambda c, cwd: calls.append(c))

    def fail_first(c, cwd):
        if c[0] == "wt.exe":
            raise OSError
        calls.append(c)
    calls.clear()
    assert guides.open_terminal(tmp_path, runner=fail_first) and calls[0][0] == "powershell.exe"


# ---- GUI
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_guide_dialog_copy_and_check(app, tmp_path):
    from PySide6.QtGui import QGuiApplication
    from pc_setup_manager.ui.dialogs import GuideDialog
    g = guides.build_guide(_prog("claudecode"), tmp_path, DATA)
    launched = []
    dlg = GuideDialog(g, launcher=lambda k: launched.append(k) or "ok")
    i = next(n for n, s in enumerate(g.steps) if s.action and s.action["type"] == "copy")
    msg = dlg.run_action(i, g.steps[i].action)
    assert QGuiApplication.clipboard().text() == g.steps[i].action["value"] and "복사" in msg
    assert dlg.buttons[i].text() == "복사됨 ✔"
    dlg.checks[0].setChecked(True)
    assert guides.load_done("claudecode") == {0}
    dlg2 = GuideDialog(g)
    assert dlg2.checks[0].isChecked() and "1 /" in dlg2.head.text()


def test_main_window_guide_links(app, tmp_path, config_dir, templates_dir):
    from pc_setup_manager.core.actions import Status
    from pc_setup_manager.ui.dialogs import InstallDialog
    from pc_setup_manager.ui.main_window import MainWindow
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.chk_test.setChecked(True)
    w.ed_test.setText(str(tmp_path))
    assert w.guide_steps("claudecode") >= 3
    assert any(lbl == "단계별 안내 보기" for lbl, _ in w.prog_menu_actions("claudecode"))
    dlg = w.show_guide("claudecode")
    assert dlg is not None and dlg.guide.steps
    rows = [{"key": "claudecode", "name": "Claude Code", "status": Status.NEEDS_SETUP.value, "message": "",
             "output": "", "version": "", "path": "", "todo": ["로그인"], "url": "", "seconds": 3}]
    opened = []
    idlg = InstallDialog(rows, guide_opener=opened.append, guide_count=w.guide_steps, finished_at="now")
    from PySide6.QtWidgets import QPushButton
    from pc_setup_manager.ui.dialogs import C_ACT
    btns = idlg.table.cellWidget(0, C_ACT).findChildren(QPushButton)
    gb = [b for b in btns if b.text().startswith("할 일")][0]
    gb.click()
    assert opened == ["claudecode"]
    w.close()


def test_official_url_placeholder_and_manual_button(app):
    g = guides.build_guide(_prog("ocam", url="https://ohsoft.net/x"), None, DATA)
    assert g.steps[0].action == {"type": "url", "value": "https://ohsoft.net/x", "label": "공식 사이트"}
    g2 = guides.build_guide(_prog("ocam", url=""), None, DATA)
    assert g2.steps[0].action is None  # 공식 사이트가 없으면 버튼만 빠짐
    from PySide6.QtWidgets import QPushButton
    from pc_setup_manager.core.actions import Status
    from pc_setup_manager.ui.dialogs import C_ACT, InstallDialog
    rows = [{"key": "ocam", "name": "oCam", "status": Status.MANUAL_REQUIRED.value, "message": "", "output": "",
             "version": "", "path": "", "todo": [], "url": "https://ohsoft.net/x", "seconds": None}]
    d = InstallDialog(rows, guide_opener=lambda k: None, guide_count=lambda k: 5, finished_at="now")
    texts = [b.text() for b in d.table.cellWidget(0, C_ACT).findChildren(QPushButton)]
    assert "설치 5단계" in texts and "공식 페이지" in texts


def test_guide_dialog_close_button_closes(app):
    from PySide6.QtWidgets import QPushButton
    from pc_setup_manager.ui.dialogs import GuideDialog
    d = GuideDialog(guides.build_guide(_prog("claudecode"), None, DATA))
    d.show()
    d.checks[0].setChecked(True)
    [b for b in d.findChildren(QPushButton) if b.text() == "닫기"][0].click()
    assert not d.isVisible()


def test_stale_record_row_has_installed_apps_button(app):
    from PySide6.QtWidgets import QPushButton
    from pc_setup_manager.core.actions import Status
    from pc_setup_manager.core.installer import STALE_RECORD_MSG
    from pc_setup_manager.ui.dialogs import C_ACT, C_TODO, InstallDialog
    rows = [{"key": "cursor", "name": "Cursor", "status": Status.MANUAL_REQUIRED.value, "message": STALE_RECORD_MSG,
             "output": "", "version": "", "path": "", "todo": [], "url": "https://cursor.com", "seconds": None}]
    d = InstallDialog(rows, finished_at="now")
    texts = [b.text() for b in d.table.cellWidget(0, C_ACT).findChildren(QPushButton)]
    assert "설치된 앱 열기" in texts and d.table.item(0, C_TODO).text() == STALE_RECORD_MSG
