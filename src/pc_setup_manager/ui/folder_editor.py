"""폴더 구조 편집 화면 (개인 / 회사 별도).

설정에서 폴더를 지우거나 이름을 바꿔도 디스크의 기존 폴더와 파일은 그대로 둔다.
"""
from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core import layouts
from ..core.config import MODES, ConfigError

MODE_NAME = {"personal": "개인 PC", "company": "회사 PC"}


class _ModeTab(QWidget):
    def __init__(self, mode: str, layout: dict):
        super().__init__()
        self.mode = mode
        self.layout_data = layout
        v = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["폴더 (연도 폴더 기준)"])
        self.tree.setEditTriggers(QTreeWidget.DoubleClicked | QTreeWidget.EditKeyPressed)
        v.addWidget(self.tree, 1)
        row = QHBoxLayout()
        for text, fn in (("최상위 폴더 추가", self.add_top), ("하위 폴더 추가", self.add_child),
                         ("이름 변경", self.rename), ("설정에서 삭제", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        files = ", ".join(Path(f).name for f in layout.get("files", {})) or "없음"
        v.addWidget(QLabel(f"함께 만드는 기본 문서: {files} (00_PC_Setup)"))
        self.lib_box = None
        if mode == "personal":
            lib = layout.get("library") or {}
            g = QGroupBox("누적 Library (연도마다 복사하지 않고 한 경로를 계속 사용)")
            f = QFormLayout(g)
            self.chk_lib = QCheckBox("Library 사용")
            self.chk_lib.setChecked(bool(lib.get("enabled")))
            self.ed_lib = QLineEdit(lib.get("default_relative", "02_Projects/00_Library"))
            self.ed_lib_sub = QPlainTextEdit("\n".join(lib.get("subfolders", [])))
            self.ed_lib_sub.setMaximumHeight(110)
            f.addRow("", self.chk_lib)
            f.addRow("처음 만들 위치", self.ed_lib)
            f.addRow("하위 폴더", self.ed_lib_sub)
            v.addWidget(g)
            self.lib_box = g
        else:
            v.addWidget(QLabel("회사 PC는 Career, Personal 폴더와 개인 Library를 만들 수 없습니다."))
        self.load(layout.get("folders", []))

    def load(self, folders: list[str]) -> None:
        self.tree.clear()
        nodes: dict[str, QTreeWidgetItem] = {}
        for rel in folders:
            parts = rel.replace("\\", "/").split("/")
            for i in range(len(parts)):
                key = "/".join(parts[: i + 1])
                if key in nodes:
                    continue
                parent = nodes.get("/".join(parts[:i])) if i else None
                it = QTreeWidgetItem(parent if parent else self.tree, [parts[i]])
                it.setFlags(it.flags() | Qt.ItemIsEditable)
                nodes[key] = it
        self.tree.expandAll()

    def folders(self) -> list[str]:
        out: list[str] = []

        def walk(it: QTreeWidgetItem, prefix: str) -> None:
            name = it.text(0).strip()
            path = f"{prefix}/{name}" if prefix else name
            out.append(path)
            for i in range(it.childCount()):
                walk(it.child(i), path)

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i), "")
        return out

    def _new_item(self, parent) -> None:
        name, ok = QInputDialog.getText(self, "폴더 추가", "폴더 이름")
        if not ok or not name.strip():
            return
        it = QTreeWidgetItem(parent if parent else self.tree, [name.strip()])
        it.setFlags(it.flags() | Qt.ItemIsEditable)
        if parent:
            parent.setExpanded(True)
        self.tree.setCurrentItem(it)

    def add_top(self) -> None:
        self._new_item(None)

    def add_child(self) -> None:
        cur = self.tree.currentItem()
        if cur is None:
            QMessageBox.information(self, "폴더 추가", "하위 폴더를 넣을 폴더를 먼저 선택하세요.")
            return
        self._new_item(cur)

    def rename(self) -> None:
        cur = self.tree.currentItem()
        if cur:
            self.tree.editItem(cur, 0)

    def remove(self) -> None:
        cur = self.tree.currentItem()
        if cur is None:
            return
        n = cur.childCount()
        msg = (f"'{cur.text(0)}'" + (f"과 하위 폴더 {n}개" if n else "") + "를 설정에서 삭제할까요?\n\n"
               "디스크에 이미 있는 폴더와 파일은 그대로 남습니다. 앞으로 새로 만들지 않을 뿐입니다.")
        if QMessageBox.question(self, "설정에서 삭제", msg) != QMessageBox.Yes:
            return
        parent = cur.parent()
        (parent.removeChild(cur) if parent else self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(cur)))

    def to_dict(self) -> dict:
        d = copy.deepcopy(self.layout_data)
        d["folders"] = self.folders()
        if self.mode == "personal":
            d["library"] = {"enabled": self.chk_lib.isChecked(), "default_relative": self.ed_lib.text().strip(),
                            "subfolders": [x.strip() for x in self.ed_lib_sub.toPlainText().splitlines() if x.strip()]}
        else:
            d["library"] = {"enabled": False}
        return d


class FolderLayoutDialog(QDialog):
    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("폴더 구조 관리")
        self.resize(760, 720)
        self.data = copy.deepcopy(data)
        self.saved = False
        v = QVBoxLayout(self)
        info = QLabel("개인 PC와 회사 PC의 폴더 구조를 따로 관리합니다. 이름을 두 번 클릭하면 바꿀 수 있습니다.\n"
                      "설정에서 폴더를 지우거나 이름을 바꿔도 디스크의 기존 폴더와 파일은 건드리지 않습니다.")
        info.setWordWrap(True)
        v.addWidget(info)
        self.tabs = QTabWidget()
        v.addWidget(self.tabs, 1)
        self._load_tabs()
        row = QHBoxLayout()
        for text, fn in (("프리셋 저장", self._save_preset), ("프리셋 불러오기", self._load_preset),
                         ("기본 구조 복원", self._restore)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.lbl = QLabel()
        row.addWidget(self.lbl, 1)
        b_save = QPushButton("검증 후 저장")
        b_save.setStyleSheet("font-weight: bold;")
        b_save.clicked.connect(self._save)
        b_close = QPushButton("닫기")
        b_close.clicked.connect(self.reject)
        row.addWidget(b_save)
        row.addWidget(b_close)
        v.addLayout(row)

    def _load_tabs(self) -> None:
        self.tabs.clear()
        self.mode_tabs = {}
        for m in MODES:
            t = _ModeTab(m, self.data["layouts"][m])
            self.mode_tabs[m] = t
            self.tabs.addTab(t, MODE_NAME[m])

    def current_data(self) -> dict:
        d = copy.deepcopy(self.data)
        for m, t in self.mode_tabs.items():
            d["layouts"][m] = t.to_dict()
        return d

    def _save_preset(self) -> None:
        from datetime import datetime
        start = str(layouts.presets_dir() / f"folders_{datetime.now():%Y%m%d_%H%M%S}.json")
        fn, _ = QFileDialog.getSaveFileName(self, "폴더 구조 프리셋 저장", start, "JSON (*.json)",
                                            options=QFileDialog.DontConfirmOverwrite)
        if not fn:
            return
        try:
            layouts.save_preset(self.current_data(), Path(fn))
        except FileExistsError:
            QMessageBox.warning(self, "저장 안 함", "같은 이름의 파일이 있습니다. 다른 이름을 지정하세요.")
            return
        except ConfigError as e:
            QMessageBox.critical(self, "검증 실패", str(e))
            return
        self.lbl.setText(f"프리셋 저장: {fn}")

    def _load_preset(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(self, "폴더 구조 프리셋 불러오기", str(layouts.presets_dir()), "JSON (*.json)")
        if not fn:
            return
        try:
            self.data = layouts.load_preset(Path(fn))
        except ConfigError as e:
            QMessageBox.critical(self, "불러오기 실패", str(e))
            return
        self._load_tabs()
        self.lbl.setText("프리셋을 불러왔습니다. '검증 후 저장'을 눌러야 적용됩니다.")

    def _restore(self) -> None:
        if QMessageBox.question(self, "기본 구조 복원", "처음 제공된 폴더 구조로 되돌릴까요? 저장하면 적용됩니다.") != QMessageBox.Yes:
            return
        self.data = layouts.load_defaults_dict()
        self._load_tabs()
        self.lbl.setText("기본 구조를 불러왔습니다. '검증 후 저장'을 눌러야 적용됩니다.")

    def _save(self) -> None:
        try:
            _, backup = layouts.save_active(self.current_data())
        except ConfigError as e:
            QMessageBox.critical(self, "검증 실패", f"저장하지 않았습니다.\n\n{e}")
            return
        self.saved = True
        QMessageBox.information(self, "저장됨", "폴더 구조를 저장했습니다." + (f"\n이전 구조 백업: {backup}" if backup else "")
                                + "\n디스크의 기존 폴더는 바뀌지 않았습니다.")
        self.accept()
