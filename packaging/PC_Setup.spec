# -*- mode: python ; coding: utf-8 -*-
# PC_Setup.exe 빌드 정의. 실행: pyinstaller packaging/PC_Setup.spec
# - 단일 EXE(onefile), 콘솔 창 없음, 관리자 권한 요청 안 함(asInvoker)
# - 기본 설정(configs/defaults)과 템플릿을 EXE 안에 포함
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(ROOT / "configs" / "defaults"), "configs/defaults"),
        (str(ROOT / "templates"), "templates"),
        (str(ROOT / "licenses"), "licenses"),
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
        (str(ROOT / "src" / "pc_setup_manager" / "ui" / "assets"), "pc_setup_manager/ui/assets"),
    ],
    hiddenimports=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PC_Setup",
    console=False,
    uac_admin=False,
    upx=False,
    version=str(ROOT / "packaging" / "version_info.txt"),
)
