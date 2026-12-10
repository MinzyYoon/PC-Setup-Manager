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

    w.run_plan()
    _wait(app, lambda: not w.running)
    root = tmp_path / "2026"
    assert (root / "01_Work").is_dir() and not (root / "03_Career").exists()
    assert any((root / "00_PC_Setup" / "Logs").glob("*_folders.log"))
