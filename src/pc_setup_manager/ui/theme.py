from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


FONT_STACK = '"Segoe UI Variable Text", "Segoe UI", "Pretendard", "Malgun Gothic", "Noto Sans CJK KR", sans-serif'
ACCENT = "#3b82f6"

LIGHT = dict(bg="#f4f6f9", card="#ffffff", border="#e3e7ee", text="#1f2937", sub="#6b7280", hover="#eef2f7",
             input="#ffffff", sel="#dbeafe", head="#f8fafc")
DARK = dict(bg="#17191d", card="#202329", border="#2f343c", text="#e5e7eb", sub="#9ca3af", hover="#2a2e35",
            input="#1b1e23", sel="#1e3a5f", head="#23272e")


ASSETS = Path(__file__).resolve().parent / "assets"


def _asset(name: str) -> str:
    return (ASSETS / name).as_posix()


def stylesheet(dark: bool) -> str:
    c = DARK if dark else LIGHT
    ind_off = "#4b5260" if dark else "#c3c9d3"
    return f"""
    * {{ font-family: {FONT_STACK}; font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {c['bg']}; }}
    QWidget {{ color: {c['text']}; }}
    QLabel#sub, QLabel[role="sub"] {{ color: {c['sub']}; }}
    QFrame#card {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
    QLabel#cardTitle {{ color: {c['sub']}; font-size: 9pt; }}
    QLabel#cardValue {{ font-size: 17pt; font-weight: 600; }}
    QLabel#cardSub {{ color: {c['sub']}; font-size: 9pt; }}
    QGroupBox {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; margin-top: 14px; padding: 10px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {c['sub']}; }}
    QPushButton, QToolButton {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 14px; }}
    QPushButton:hover, QToolButton:hover {{ background: {c['hover']}; }}
    QPushButton:disabled {{ color: {c['sub']}; }}
    QPushButton::menu-indicator {{ width: 0; }}
    QToolButton::menu-indicator {{ image: none; width: 0; }}
    QPushButton#primary {{ background: {ACCENT}; color: white; border: none; font-weight: 600; padding: 9px 30px; }}
    QPushButton#primary:hover {{ background: #2563eb; }}
    QPushButton#primary:disabled {{ background: #93b4ea; }}
    QPushButton#launch {{ background: #16a34a; color: white; border: none; font-weight: 600; padding: 7px 22px; }}
    QPushButton#launch:hover {{ background: #15803d; }}
    QComboBox, QLineEdit, QSpinBox {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 5px 8px; }}
    QComboBox:hover, QLineEdit:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ image: url({_asset("chevron_down.svg")}); width: 12px; height: 12px; }}
    QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 20px; background: transparent; }}
    QSpinBox::up-arrow {{ image: url({_asset("chevron_up.svg")}); width: 10px; height: 10px; }}
    QSpinBox::down-arrow {{ image: url({_asset("chevron_down.svg")}); width: 10px; height: 10px; }}
    QCheckBox::indicator, QTreeView::indicator {{ width: 16px; height: 16px; border-radius: 5px;
        border: 1.5px solid {ind_off}; background: {c['input']}; }}
    QCheckBox::indicator:checked, QTreeView::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};
        image: url({_asset("check.svg")}); }}
    QTreeView::indicator:indeterminate {{ background: {ACCENT}; border-color: {ACCENT}; image: url({_asset("dash.svg")}); }}
    QTreeView::indicator:disabled {{ background: {c['border']}; border-color: {c['border']}; }}
    QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {ind_off}; background: {c['input']}; }}
    QRadioButton::indicator:checked {{ width: 6px; height: 6px; border-radius: 8px; border: 5px solid {ACCENT}; background: white; }}
    QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['border']}; selection-background-color: {c['sel']}; }}
    QTabWidget::pane {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; top: -1px; }}
    QTabBar::tab {{ background: transparent; border: none; padding: 8px 16px; margin-right: 4px; color: {c['sub']}; }}
    QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {ACCENT}; font-weight: 600; }}
    QTreeWidget, QPlainTextEdit {{ background: {c['card']}; border: none; alternate-background-color: {c['head']}; }}
    QTreeWidget::item {{ padding: 3px 0; }}
    QTreeWidget::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
    QHeaderView::section {{ background: {c['head']}; border: none; border-bottom: 1px solid {c['border']}; padding: 6px; color: {c['sub']}; }}
    QProgressBar {{ background: {c['border']}; border: none; border-radius: 4px; max-height: 8px; }}
    QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
    QMenu {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {c['sel']}; }}
    QStatusBar {{ color: {c['sub']}; }}
    QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px; }}
    """


def apply_theme(app: QApplication, dark: bool) -> None:
    app.setStyle("Fusion")
    if not dark:
        app.setPalette(app.style().standardPalette())
        app.setStyleSheet(stylesheet(False))
        return
    p = QPalette()
    base, alt, text = QColor(32, 35, 41), QColor(23, 25, 29), QColor(229, 231, 235)
    p.setColor(QPalette.Window, alt)
    p.setColor(QPalette.WindowText, text)
    p.setColor(QPalette.Base, base)
    p.setColor(QPalette.AlternateBase, QColor(35, 39, 46))
    p.setColor(QPalette.ToolTipBase, base)
    p.setColor(QPalette.ToolTipText, text)
    p.setColor(QPalette.Text, text)
    p.setColor(QPalette.Button, base)
    p.setColor(QPalette.ButtonText, text)
    p.setColor(QPalette.Highlight, QColor(59, 130, 246))
    p.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(120, 120, 120))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(120, 120, 120))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(120, 120, 120))
    app.setPalette(p)
    app.setStyleSheet(stylesheet(True))


INSTALL_TYPE_LABEL = {"AUTO": "자동", "SEMI_AUTO": "자동+로그인", "MANUAL": "직접 설치"}
INSTALL_TYPE_COLOR = {"AUTO": "#2e9d5b", "SEMI_AUTO": "#d08a1c", "MANUAL": "#8a8f98"}
APPROVAL_LABEL = {"UNVERIFIED": "승인 확인 전", "APPROVED": "승인됨", "REJECTED": "사용 불가"}
