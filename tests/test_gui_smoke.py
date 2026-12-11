"""GUI 스모크 테스트 (화면 없이 offscreen으로 실행)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pc_setup_manager.ui.main_window import COL_NAME, MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wait(app, cond, ms=5000):
    import time
    end = time.time() + ms / 1000
    while not cond() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert cond()


def test_window_modes_and_run(app, tmp_path, config_dir, templates_dir):
    w = MainWindow(config_dir, templates_dir)
    w.chk_test.setChecked(True)
    w.ed_test.setText(str(tmp_path))
    w.sp_year.setValue(2026)
    w.refresh_preview()
    sel = {p.key for p, _ in w.selected_programs()}
    assert {"alcapture", "cursor", "renderdoc"} <= sel and "gitlens" not in sel

    w.rb_company.setChecked(True)
    assert w.selected_programs() == []  # 회사 모드 기본 선택 없음
    assert "cursor" not in w.items_by_key  # AI 도구는 회사 후보 아님
    assert not (w.items_by_key["git"].flags() & Qt.ItemIsEnabled)  # 승인 전 선택 불가

    w._headless = True
    w.run_plan()
    _wait(app, lambda: not w.running)
    root = tmp_path / "2026"
    assert (root / "01_Work").is_dir() and not (root / "03_Career").exists()
    assert any((root / "00_PC_Setup" / "Logs").glob("*_setup.log"))
    # AI 도구용 파일
    assert (root / "AGENTS.md").is_file() and "@AGENTS.md" in (root / "CLAUDE.md").read_text(encoding="utf-8")
    import json
    env = json.loads((root / "00_PC_Setup" / "ENVIRONMENT.json").read_text(encoding="utf-8"))
    assert env["pc"]["mode"] == "company" and env["root"] == str(root)
    assert not any("Career" in f["path"] for f in env["folders"])
    w._refresh_environment()  # 다시 갱신하면 이전 파일은 Logs에 백업
    assert any((root / "00_PC_Setup" / "Logs").glob("ENVIRONMENT_*.json"))


def test_program_manager_add_and_save(app, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from pc_setup_manager.core import catalog_store as store
    from pc_setup_manager.ui.program_manager import ProgramManagerDialog

    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Aseprite", True)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: errors.append(a[2])))
    data = store.load_active_dict()
    dlg = ProgramManagerDialog(data)
    dlg._add()
    assert dlg.current and dlg.current["key"] == "aseprite"
    dlg._save()  # 공식 URL이 비어 있어(https://) 검증 실패해야 함
    assert errors and not dlg.saved
    dlg.ed_url.setText("https://www.aseprite.org/")
    dlg.cb_type.setCurrentIndex(dlg.cb_type.findData("AUTO"))
    dlg.ed_winget.setText("Igara.Aseprite")
    dlg._save()
    assert dlg.saved
    cat = store.load_active()
    k = cat.by_key("aseprite")
    assert k.install_type == "AUTO" and k.installer["winget_id"] == "Igara.Aseprite" and not k.package_verified


def test_delete_required_program_and_dependency(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from pc_setup_manager.core import catalog_store as store
    from pc_setup_manager.ui.program_manager import ProgramManagerDialog

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    dlg = ProgramManagerDialog(store.load_active_dict())
    dlg.current = dlg._find("git")  # 필수 + Claude Code가 의존
    assert dlg.current["required"]
    dlg._delete()
    dlg._save()
    assert dlg.saved
    cat = store.load_active()
    assert "git" not in [p.key for p in cat.programs]
    assert "git" not in cat.by_key("claudecode").depends_on
    cat2, _ = store.restore_defaults()
    assert "git" in [p.key for p in cat2.programs]


def test_run_scopes(app, tmp_path, config_dir, templates_dir):
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.chk_test.setChecked(True)
    w.ed_test.setText(str(tmp_path))
    w.sp_year.setValue(2026)
    w.cb_fpreset.setCurrentIndex(w.cb_fpreset.findData("pc_minzy"))  # Library가 있는 구조
    w.refresh_preview()
    from pc_setup_manager.core.actions import Plan
    from pc_setup_manager.core.installer import build_install_plan
    # 폴더 생성만
    w.cb_scope.setCurrentIndex(w.cb_scope.findData("folders"))
    assert w.btn_run.text() == "폴더 만들기"
    w.run_plan(w.plan, Plan("없음"))
    _wait(app, lambda: not w.running)
    assert (tmp_path / "2026" / "01_Work").is_dir()
    # 테스트 폴더에서 만든 Library는 저장하지 않음 (실제 위치에 테스트 경로가 섞이지 않게)
    from pc_setup_manager.core import settings
    assert settings.library_path() is None
    assert (tmp_path / "2026" / "02_Projects" / "00_Library").is_dir()


def test_folder_editor_save(app, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from pc_setup_manager.core import layouts
    from pc_setup_manager.ui.folder_editor import FolderLayoutDialog

    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("06_Extra", True)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    dlg = FolderLayoutDialog(layouts.load_active_dict())
    tab = dlg.mode_tabs["personal"]
    tab.add_top()
    top = [tab.tree.topLevelItem(i).text(0) for i in range(tab.tree.topLevelItemCount())]
    assert "06_Extra" in top
    item = next(tab.tree.topLevelItem(i) for i in range(tab.tree.topLevelItemCount())
                if tab.tree.topLevelItem(i).text(0) == "04_Personal")
    tab.tree.setCurrentItem(item)
    tab.remove()
    dlg._save()
    assert dlg.saved
    f = layouts.load_active()["personal"].folders
    assert "06_Extra" in f and "04_Personal" not in f


def test_role_preset_and_required_column(app, config_dir, templates_dir):
    from PySide6.QtCore import Qt

    from pc_setup_manager.core import role_presets
    from pc_setup_manager.ui.main_window import COL_NAME, COL_REQ, MainWindow

    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    assert w.items_by_key["git"].text(COL_REQ) == "✔" and w.items_by_key["maya"].text(COL_REQ) == ""
    assert "✔" not in w.items_by_key["git"].text(COL_NAME)
    artist = next(r for r in role_presets.load() if r.key == "artist")
    w.apply_role(artist)
    sel = {p.key for p, _ in w.selected_programs()}
    assert {"maya", "3dsmax", "zbrush", "git", "chrome"} <= sel and "visualstudio" not in sel
    w.rb_company.setChecked(True)
    w.apply_role(artist)
    assert w.selected_programs() == []
    assert w.items_by_key["maya"].checkState(COL_NAME) == Qt.Unchecked


def test_status_cards_and_filter(app, config_dir, templates_dir):
    from pc_setup_manager.core.detection import Detection
    from pc_setup_manager.ui.main_window import MainWindow

    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.detections = {"git": Detection(True, "2.47", "C:\\Git", "registry"),
                    "chrome": Detection(False, "", "", "registry")}
    w._update_status()
    assert w.card_pc.value.text().startswith("1 /")
    assert "이미 설치 1" in w.card_todo.sub.text()
    w.cb_filter.setCurrentIndex(w.cb_filter.findData("installed"))
    assert not w.items_by_key["git"].isHidden() and w.items_by_key["chrome"].isHidden()
    w.cb_filter.setCurrentIndex(w.cb_filter.findData("selected"))
    assert w.items_by_key["maya"].isHidden() and not w.items_by_key["chrome"].isHidden()


def test_program_info_panel(app, config_dir, templates_dir):
    from pc_setup_manager.ui.main_window import COL_NOTE, MainWindow

    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    it = w.items_by_key["pureref"]
    assert "무드보드" in it.text(COL_NOTE)
    w._show_info(it)
    assert "PureRef" in w.lbl_info.text() and w.btn_site.isEnabled() and w._info_url.startswith("https://")


def test_winget_search_fills_id_and_verifies(app, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from pc_setup_manager.core import catalog_store as store
    from pc_setup_manager.core.winget import SearchHit, WingetClient
    from pc_setup_manager.ui.program_manager import ProgramManagerDialog

    def runner(args, timeout):
        if args[1] == "--version":
            return 0, "v1.12"
        if args[1] == "show":
            return 0, "Found Aseprite [Igara.Aseprite]\nHomepage: https://www.aseprite.org/\n"
        return 1, ""

    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Aseprite", True)))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    dlg = ProgramManagerDialog(store.load_active_dict(), winget=WingetClient(runner=runner))
    dlg._add()

    class FakeSearch:
        def __init__(self, *a):
            self.selected = SearchHit("Aseprite", "Igara.Aseprite", "1.3")

        def exec(self):
            return True

    dlg._search_winget(dialog_factory=FakeSearch)
    p = dlg.current
    assert p["install_type"] == "AUTO" and p["installer"]["winget_id"] == "Igara.Aseprite"
    assert p["official_url"] == "https://www.aseprite.org/"
    assert "Igara.Aseprite" in p["verification"].get("verified_ids", [])


def test_root_folder_and_folder_presets(app, tmp_path, config_dir, templates_dir):
    from pc_setup_manager.core.preset import SetupPreset
    from pc_setup_manager.ui.main_window import MainWindow

    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.chk_test.setChecked(True)
    w.ed_test.setText(str(tmp_path))
    w.ed_root.setText("Workspace")
    w.refresh_preview()
    assert w.target().year_root == tmp_path / "Workspace"
    w.ed_root.setText("")
    assert w.target().year_root == tmp_path
    w.ed_root.setText("a/b")
    assert w.target() is None
    w.ed_root.setText("2026")
    # 폴더 구조 프리셋: 개발자 → Repos 폴더, 회사 모드에서는 Personal 제외
    w.cb_fpreset.setCurrentIndex(w.cb_fpreset.findData("developer"))
    w._on_folder_preset()
    descs = [i.action.describe() for i in w.plan.items]
    assert any("02_Repos" in d for d in descs) and any("06_Personal" in d for d in descs)
    w.rb_company.setChecked(True)
    w.refresh_preview()
    descs = [i.action.describe() for i in w.plan.items]
    assert any("02_Repos" in d for d in descs) and not any("Personal" in d for d in descs)
    assert "제외" in w.lbl_fpreset.text()
    # 이전 형식(연도 사용) 구성 파일은 연도를 최상위 폴더 이름으로
    w.apply_preset(SetupPreset(mode="personal", year=2027, test_root=str(tmp_path)))
    assert w.ed_root.text() == "2027"


def test_save_and_delete_my_presets(app, tmp_path, config_dir, templates_dir):
    from pc_setup_manager.core import folder_presets, role_presets
    from pc_setup_manager.ui.main_window import COL_NAME, MainWindow

    from PySide6.QtCore import Qt

    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    # 프로그램: 크롬 체크 해제 + 메이아 체크 후 저장 → 저장한 그대로 다시 적용
    w.items_by_key["chrome"].setCheckState(COL_NAME, Qt.Unchecked)
    w.items_by_key["maya"].setCheckState(COL_NAME, Qt.Checked)
    w._test_preset_name = "우리팀 아트"
    w._save_role_preset()
    mine = next(r for r in role_presets.load() if r.name == "우리팀 아트")
    assert mine.custom and "maya" in mine.programs and "chrome" not in mine.programs
    w._apply_selection_defaults()
    w.apply_role(mine)
    sel = {p.key for p, _ in w.selected_programs()}
    assert "maya" in sel and "chrome" not in sel
    assert role_presets.user_path().is_file()
    # 같은 이름 다시 저장 → 거부
    w._save_role_preset()
    assert sum(r.name == "우리팀 아트" for r in role_presets.load()) == 1
    w.cb_role.setCurrentIndex(w.cb_role.findData(mine.key))
    w._delete_role_preset()
    assert all(r.name != "우리팀 아트" for r in role_presets.load())
    # 폴더 구조: 개발자 프리셋을 고른 상태로 저장 → 목록에 생기고 선택됨
    w.cb_fpreset.setCurrentIndex(w.cb_fpreset.findData("developer"))
    w._on_folder_preset()
    w._test_preset_name = "내 개발 구조"
    w._save_folder_preset()
    fp = next(p for p in folder_presets.load() if p.name == "내 개발 구조")
    assert fp.custom and "02_Repos" in fp.folders and w.cb_fpreset.currentData() == fp.key
    w._delete_folder_preset()
    assert all(p.name != "내 개발 구조" for p in folder_presets.load())
    # 기본 프리셋은 삭제 불가
    w.cb_fpreset.setCurrentIndex(w.cb_fpreset.findData("simple"))
    w._delete_folder_preset()
    assert any(p.key == "simple" for p in folder_presets.load())


def test_about_and_license_files(app, config_dir, templates_dir):
    from pathlib import Path
    w = MainWindow(config_dir, templates_dir)
    assert "MIT" in w.about_text() and "LGPL-3.0" in w.about_text()
    root = Path(__file__).resolve().parents[1]
    assert "MIT License" in (root / "LICENSE").read_text(encoding="utf-8")
    for f in ("LGPL-3.0.txt", "GPL-3.0.txt", "PSF-Python.txt"):
        assert (root / "licenses" / f).stat().st_size > 1000


def test_update_state_display(app, config_dir, templates_dir):
    from pc_setup_manager.core.detection import Detection
    from pc_setup_manager.core.winget import ListedPackage
    from pc_setup_manager.ui.main_window import COL_STATUS
    w = MainWindow(config_dir, templates_dir)
    w.detections = {"chrome": Detection(True, "158.0"), "notepadpp": Detection(True, "8.7"),
                    "alcapture": Detection(True, "3.29")}
    w._on_listed([ListedPackage("Google Chrome", "Google.Chrome.EXE", "158.0", "159.0"),
                  ListedPackage("Notepad++", "Notepad++.Notepad++", "8.7", "")])
    assert "업데이트 있음" in w.items_by_key["chrome"].text(COL_STATUS)
    assert "최신" in w.items_by_key["notepadpp"].text(COL_STATUS)
    assert w.items_by_key["alcapture"].text(COL_STATUS) == "설치됨 3.29"


def test_close_blocked_while_running(app, config_dir, templates_dir):
    from PySide6.QtGui import QCloseEvent
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.running = True
    ev = QCloseEvent()
    w.closeEvent(ev)
    assert not ev.isAccepted()
    w.running = False


def test_program_context_menu_actions(app, config_dir, templates_dir):
    from pc_setup_manager.core.detection import Detection
    w = MainWindow(config_dir, templates_dir)
    w.detections = {"notepadpp": Detection(True, "8.9", "C:/x/notepad++.exe")}
    labels = [a for a, _ in w.prog_menu_actions("notepadpp")]
    assert labels[0] == "실행" and "공식 사이트 열기" in labels
    assert [a for a, _ in w.prog_menu_actions("vlc")] == ["단계별 안내 보기", "공식 사이트 열기"]


def test_resume_selection_restores_and_deletes(app, config_dir, templates_dir):
    from pc_setup_manager.core import paths
    from pc_setup_manager.core.preset import save_preset
    w = MainWindow(config_dir, templates_dir)
    w.items_by_key["vlc"].setCheckState(COL_NAME, Qt.Checked)
    f = paths.user_data_dir() / "_resume_selection.json"
    save_preset(w.current_preset(), f)
    w2 = MainWindow(config_dir, templates_dir)
    w2.resume_selection(f)
    assert w2.items_by_key["vlc"].checkState(COL_NAME) == Qt.Checked and not f.exists()


def test_ai_tab_filters_and_goto_program(app, config_dir, templates_dir):
    w = MainWindow(config_dir, templates_dir)
    assert w.tabs.tabText(w.ai_tab_index).startswith("AI 도구")
    root = w.tree_ai.invisibleRootItem()
    assert root.childCount() >= 5
    w.cb_ai_filter.setCurrentIndex(w.cb_ai_filter.findData("installable"))
    first = w.tree_ai.topLevelItem(0).child(0)
    w.tree_ai.setCurrentItem(first)
    assert w._ai_tool and w._ai_tool.program
    w._ai_goto_program()
    assert w.tabs.currentIndex() == 0 and w.tree_prog.currentItem() is w.items_by_key[w._ai_tool.program]


def test_install_space_excludes_installed(app, config_dir, templates_dir):
    from pc_setup_manager.core.detection import Detection
    w = MainWindow(config_dir, templates_dir)
    progs = [w.catalog.by_key("unreal"), w.catalog.by_key("blender")]
    need, free, drive = w.install_space(progs)
    assert need == 61500 and (free is not None or os.name != "nt")
    w.detections = {"unreal": Detection(True, "5.8")}
    assert w.install_space(progs)[0] == 1500


def test_selection_dialog_groups(app, config_dir, templates_dir):
    from pc_setup_manager.core.detection import Detection
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    for key, it in w.items_by_key.items():
        it.setCheckState(0, Qt.Unchecked)
    for key in ("blender", "notion", "kakaotalk", "git"):
        w.items_by_key[key].setCheckState(0, Qt.Checked)
    w.detections = {"git": Detection(True, "2.47")}
    groups = {title: [r[0] for r in rows] for title, _, rows in w.selection_groups()}
    names = {k: w.catalog.by_key(k).name for k in ("blender", "notion", "kakaotalk", "git")}
    assert groups["새로 설치 · 자동"] == [names["blender"]]
    assert groups["새로 설치 · 설치 후 로그인 필요"] == [names["notion"]]
    assert groups["직접 설치 (공식 사이트 안내만)"] == [names["kakaotalk"]]
    assert groups["이미 설치됨 · 건너뜀"] == [names["git"]]
    w.show_selection()
    dlg = w._last_selection_dialog
    assert "Blender" in dlg.text and "[이미 설치됨 · 건너뜀] 1개" in dlg.text
    w.card_todo.clicked.emit()  # 카드 클릭으로도 열림


def test_update_button_and_preset_menu(app, config_dir, templates_dir):
    from pc_setup_manager.core.updater import UpdateInfo
    from pc_setup_manager import RUNTIME
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    assert w.btn_update.isHidden()
    w._on_update_checked(UpdateInfo("99.0.0", RUNTIME), "", quiet=True)
    assert not w.btn_update.isHidden() and "99.0.0" in w.btn_update.text()
    w._on_update_checked(None, "offline", quiet=True)  # 실패해도 조용히
    texts = [a.text() for a in w.btn_role_menu.menu().actions()]
    assert "프리셋 내보내기 (파일로 저장)…" in texts and "프리셋 가져오기 (파일에서)…" in texts


def test_select_all_and_none(app, config_dir, templates_dir):
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.set_all_checked(True)
    assert len(w.selected_programs()) == len(w.items_by_key)
    w.set_all_checked(False)
    assert w.selected_programs() == []
    # 보기 필터에 걸린 것만
    w.cb_filter.setCurrentIndex(w.cb_filter.findData("installed"))
    w.set_all_checked(True)
    assert w.selected_programs() == []  # 설치 감지 전이라 설치됨 항목 없음
    w.cb_filter.setCurrentIndex(0)
    # 회사 PC는 승인된 것만
    w.rb_company.setChecked(True)
    w.set_all_checked(True)
    assert all(p.selectable_in("company") for p, _ in w.selected_programs())


def test_live_progress_in_list(app, tmp_path, config_dir, templates_dir):
    from pc_setup_manager.core.actions import Plan
    from pc_setup_manager.core.installer import build_install_plan
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.set_all_checked(False)
    for k in ("kakaotalk", "ocam"):
        w.items_by_key[k].setCheckState(COL_NAME, Qt.Checked)
    ip = build_install_plan(w.selected_programs(), w._new_context())
    w._combined = Plan("t", ip.items)
    w._prepare_live_list(w._combined)
    dlg = w._progress_dlg
    assert dlg is not None and len(dlg.rows) == 2
    first, second = (i.action.program.key for i in ip.items)
    from pc_setup_manager.ui.main_window import COL_STATUS
    assert w.items_by_key[first].text(COL_STATUS) == "▶ 설치 중…"
    assert w.items_by_key[second].text(COL_STATUS) == "대기 중"
    w.run_plan(Plan("없음"), ip)
    _wait(app, lambda: not w.running, ms=30000)
    assert all(w.items_by_key[k].text(COL_STATUS) not in ("대기 중", "▶ 설치 중…") for k in (first, second))
    dlg = w._progress_dlg
    assert dlg.finished and "설치 끝" in dlg.head.text()
    st = {r["key"]: r["status"] for r in dlg.rows}
    assert all(v not in ("wait", "run") for v in st.values())
    assert w.last_result_path().is_file()
    # 다시 열기 (저장된 결과)
    w._progress_dlg = None
    again = w.show_last_result()
    assert again is not None and again.finished and len(again.rows) == 2


def test_pending_install_resume(app, config_dir, templates_dir):
    from pc_setup_manager.core.actions import Plan
    from pc_setup_manager.core.installer import build_install_plan
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.set_all_checked(False)
    w.items_by_key["ocam"].setCheckState(COL_NAME, Qt.Checked)
    ip = build_install_plan(w.selected_programs(), w._new_context())
    w._save_pending(ip)
    assert w.pending_path().is_file()
    # 앱이 꺼졌다가 다시 켜진 상황
    w2 = MainWindow(config_dir, templates_dir)
    w2._headless = True
    w2.set_all_checked(False)
    assert w2.offer_pending_resume(ask=lambda: True)
    assert [p.key for p, _ in w2.selected_programs()] == ["ocam"]
    assert not w2.pending_path().exists()
    # 정상 종료하면 지워짐
    w.run_plan(Plan("없음"), ip)
    _wait(app, lambda: not w.running)
    assert not w.pending_path().exists()


def test_test_folder_library_not_reused_for_real_target(app, tmp_path, config_dir, templates_dir):
    from pc_setup_manager.core import settings
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    test_root = tmp_path / "PCSetupTest"
    w.ed_test.setText(str(test_root))
    settings.save(library_path=str(test_root / "2026" / "02_Projects" / "00_Library"))
    w.chk_test.setChecked(True)
    assert w._effective_library_path() is not None
    w.chk_test.setChecked(False)
    assert w._effective_library_path() is None


def test_preset_file_includes_folders_and_install_root(app, tmp_path, config_dir, templates_dir):
    from pc_setup_manager.core.preset import load_preset, save_preset
    w = MainWindow(config_dir, templates_dir)
    w._headless = True
    w.cb_fpreset.setCurrentIndex(w.cb_fpreset.findData("pc_minzy"))
    w.ed_install_root.setText(r"D:\Apps")
    f = save_preset(w.current_preset(), tmp_path / "p.json")
    pr = load_preset(f)
    assert pr.folder_preset == "pc_minzy" and "03_Career" in pr.folders and pr.install_root == r"D:\Apps"
    # 다른 PC: 같은 키가 없으면 폴더 목록으로 '내 프리셋'을 만들어 고름
    w.cb_fpreset.setCurrentIndex(w.cb_fpreset.findData("standard"))
    w.ed_install_root.setText("")
    pr.folder_preset = "someone_else"
    pr.folder_preset_name = "남의 구조"
    w.apply_preset(pr)
    assert w.cb_fpreset.currentText().startswith("남의 구조 (가져옴)")
    assert "03_Career" in w.current_layout()[0].folders and w.ed_install_root.text() == r"D:\Apps"
    # 다시 가져와도 중복으로 만들지 않음
    n = w.cb_fpreset.count()
    w.apply_preset(pr)
    assert w.cb_fpreset.count() == n
