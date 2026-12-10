"""실제 프로그램 제거는 이 앱이 직접 하지 않는다.

MVP에서는 Windows의 '설치된 앱' 화면(설정 > 앱 > 설치된 앱)을 열어, 사용자가 Windows의 제거 절차를 따르게 한다.
회사 PC에서는 제거도 사내 정책(관리자 권한, IT 승인)에 따라 Windows가 판단한다.
"""
from __future__ import annotations

import os

from PySide6.QtWidgets import QMessageBox

INSTALLED_APPS_URI = "ms-settings:appsfeatures"


def open_installed_apps(parent=None) -> bool:
    answer = QMessageBox.question(
        parent if not isinstance(parent, bool) else None, "설치된 앱 관리",
        "Windows의 '설치된 앱' 화면을 엽니다.\n\n"
        "· 이 앱은 프로그램을 직접 제거하지 않습니다\n"
        "· 제거는 Windows 화면에서 직접 확인하고 진행하세요\n"
        "· 회사 PC는 사내 정책에 따라 제거가 제한될 수 있습니다")
    if answer != QMessageBox.Yes:
        return False
    if os.name == "nt":
        os.startfile(INSTALLED_APPS_URI)  # noqa: S606 - Windows 설정 화면
        return True
    QMessageBox.information(None, "Windows 전용", "Windows에서만 열 수 있습니다.")
    return False
