from __future__ import annotations

import sys


def main() -> int:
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
    win.show()
    return app.exec()
