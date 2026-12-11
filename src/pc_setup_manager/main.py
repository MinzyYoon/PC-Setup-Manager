from __future__ import annotations

import sys


def self_test() -> int:
    """EXE 패키징 점검: 포함된 기본 설정·템플릿을 읽고 Qt를 불러온다. 파일을 만들거나 바꾸지 않는다."""
    from PySide6 import QtWidgets  # noqa: F401  Qt 플러그인 포함 여부 확인

    from . import __version__
    from .core import catalog_store, layouts, paths
    from .core.config import parse_catalog

    catalog = parse_catalog(catalog_store.load_defaults_dict())
    modes = layouts.parse_layouts(layouts.load_defaults_dict())
    tpl = paths.resource_dir("templates")
    missing = [f for m in modes.values() for f in m.files.values() if not (tpl / f).is_file()]
    if missing:
        raise FileNotFoundError(f"템플릿 누락: {missing}")
    print(f"self-test OK v{__version__}: programs={len(catalog.programs)} modes={sorted(modes)}")
    return 0


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        try:
            return self_test()
        except Exception as e:  # noqa: BLE001
            print(f"self-test FAILED: {e}", file=sys.stderr)
            return 1
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .core.config import ConfigError
    from .ui.main_window import MainWindow
    from .ui.theme import apply_theme

    app = QApplication(sys.argv)
    apply_theme(app, dark=False)
    try:
        win = MainWindow()
    except ConfigError as e:
        QMessageBox.critical(None, "설정 파일 오류", str(e))
        return 1
    from .core.elevation import resume_file_from_argv
    resume = resume_file_from_argv(sys.argv[1:])
    if resume:
        win.resume_selection(resume)
    win.show()
    if not resume:
        win.offer_pending_resume()  # 지난 설치가 중간에 끊겼으면 이어하기 제안
    return app.exec()
