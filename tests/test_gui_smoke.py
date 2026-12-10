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


def test_program_manager_add_and_save(app, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from pc_setup_manager.core import catalog_store as store
    from pc_setup_manager.ui.program_manager import ProgramManagerDialog

    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Krita", True)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: errors.append(a[2])))
    data = store.load_active_dict()
    dlg = ProgramManagerDialog(data)
    dlg._add()
    assert dlg.current and dlg.current["key"] == "krita"
    dlg._save()  # 공식 URL이 비어 있어(https://) 검증 실패해야 함
    assert errors and not dlg.saved
    dlg.ed_url.setText("https://krita.org/en/download/")
    dlg.cb_type.setCurrentIndex(dlg.cb_type.findData("AUTO"))
    dlg.ed_winget.setText("KDE.Krita")
    dlg._save()
    assert dlg.saved
    cat = store.load_active()
    k = cat.by_key("krita")
    assert k.install_type == "AUTO" and k.installer["winget_id"] == "KDE.Krita" and not k.package_verified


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
