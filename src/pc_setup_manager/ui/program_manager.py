"""프로그램 관리 화면: 설치 목록 자체를 편집한다.

- 목록에서 삭제는 실제 프로그램 제거가 아니다.
- 저장 전 검증 → 회사 승인 보호 → 기존 목록 백업 → 저장.
- 임의 명령/스크립트 등록은 지원하지 않는다 (설치 수단은 winget / VS Code 확장 / 수동 안내만).
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSplitter, QTableWidget, QTableWidgetItem,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core import catalog_store as store
from ..core import paths
from ..core.config import APPROVAL_VALUES, INSTALL_TYPES, KEY_RE, URL_RE, ConfigError, parse_catalog
from ..core.winget import homepage_from_show, WingetClient
from .uninstall import open_installed_apps
from .winget_search import WingetSearchDialog
from .theme import APPROVAL_LABEL, INSTALL_TYPE_COLOR, INSTALL_TYPE_LABEL

ROLE = Qt.UserRole + 1
METHOD_LABEL = {"winget": "winget", "vscode_extension": "VS Code 확장", "manual": "수동 안내 (공식 페이지)"}
VERIFY_LABEL = {"verified": "검증됨 (이 PC의 winget)", "id_confirmed_via_mirror": "ID 확인됨 (공개 카탈로그)",
                "unverified": "미검증 → 자동 설치 안 함", "failed": "검증 실패 → 자동 설치 안 함",
                "not_found": "winget에 없음", "n/a": "해당 없음"}


def _slug(name: str, existing: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:30] or "custom"
    if not base[0].isalnum():
        base = "p_" + base
    key, n = base, 1
    while key in existing or not KEY_RE.match(key):
        n += 1
        key = f"{base}_{n}"[:40]
    return key


class ProgramManagerDialog(QDialog):
    def __init__(self, data: dict, parent=None, winget: WingetClient | None = None):
        super().__init__(parent)
        self.setWindowTitle("프로그램 관리")
        self.resize(1180, 760)
        self.original = copy.deepcopy(data)
        self.data = copy.deepcopy(data)
        self.winget = winget or WingetClient()
        self.current: dict | None = None
        self.saved = False
        self._build()
        self._rebuild_tree()

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        lay = QVBoxLayout(self)
        info = QLabel("설치 목록을 편집합니다. 목록에서 삭제해도 PC의 프로그램은 제거되지 않습니다. "
                      "저장하면 검증 후 기존 목록을 백업하고 적용합니다. "
                      "설치 정보(방식, winget ID, 버전)를 바꾼 항목은 회사 승인이 '승인 확인 전'으로 돌아갑니다.")
        info.setWordWrap(True)
        lay.addWidget(info)
        split = QSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["프로그램", "방식"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.currentItemChanged.connect(self._on_select)
        ll.addWidget(self.tree)
        r1 = QHBoxLayout()
        for text, fn in (("프로그램 추가", self._add), ("복제", self._duplicate), ("목록에서 삭제", self._delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r1.addWidget(b)
        ll.addLayout(r1)
        r2 = QHBoxLayout()
        for text, fn in (("카테고리 추가", self._cat_add), ("카테고리 이름 변경", self._cat_rename),
                         ("빈 카테고리 삭제", self._cat_delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r2.addWidget(b)
        ll.addLayout(r2)
        split.addWidget(left)

        self.form_widget = QWidget()
        fl = QVBoxLayout(self.form_widget)
        g1 = QGroupBox("기본 정보")
        f1 = QFormLayout(g1)
        self.lbl_key = QLabel()
        self.ed_name = QLineEdit()
        self.cb_cat = QComboBox()
        self.chk_required = QCheckBox("필수 프로그램 (✔ 표시)")
        self.chk_default = QCheckBox("개인 PC에서 기본 체크")
        self.chk_personal = QCheckBox("개인 PC에서 사용")
        f1.addRow("key", self.lbl_key)
        f1.addRow("이름", self.ed_name)
        self.ed_desc = QLineEdit()
        self.ed_desc.setMaxLength(200)
        self.ed_desc.setPlaceholderText("어떤 프로그램인지 한 줄 설명 (예: 레퍼런스 이미지 무드보드 툴)")
        f1.addRow("설명", self.ed_desc)
        f1.addRow("카테고리", self.cb_cat)
        f1.addRow("분류", self.chk_required)
        f1.addRow("", self.chk_default)
        f1.addRow("사용 모드", self.chk_personal)
        self.chk_company = QCheckBox("회사 PC 사용 후보")
        self.cb_approval = QComboBox()
        for v in APPROVAL_VALUES:
            self.cb_approval.addItem(APPROVAL_LABEL[v], v)
        self.ed_company_note = QLineEdit()
        f1.addRow("", self.chk_company)
        f1.addRow("회사 승인", self.cb_approval)
        f1.addRow("회사 확인 사항", self.ed_company_note)
        fl.addWidget(g1)

        g2 = QGroupBox("설치")
        f2 = QFormLayout(g2)
        self.cb_type = QComboBox()
        for t in INSTALL_TYPES:
            self.cb_type.addItem(f"{t} · {INSTALL_TYPE_LABEL[t]}", t)
        self.cb_method = QComboBox()
        for m, lab in METHOD_LABEL.items():
            self.cb_method.addItem(lab, m)
        self.cb_type.currentIndexChanged.connect(self._sync_method)
        self.cb_method.currentIndexChanged.connect(self._sync_fields)
        self.ed_winget = QLineEdit()
        self.ed_winget.setPlaceholderText("예: Git.Git (버전 선택을 쓰면 비워두고 아래 버전 표에 입력)")
        self.ed_ext = QLineEdit()
        self.ed_ext.setPlaceholderText("예: eamodio.gitlens")
        self.cb_scope = QComboBox()
        for lab, v in (("설치 프로그램 기본값", None), ("현재 사용자 (user)", "user"), ("모든 사용자 (machine)", "machine")):
            self.cb_scope.addItem(lab, v)
        self.ed_override = QLineEdit()
        self.ed_override.setPlaceholderText("설치 프로그램 인자 (선택). 예: --passive --add ...  (& | ; 등 사용 불가)")
        self.ed_url = QLineEdit()
        self.chk_admin = QCheckBox("관리자 권한 필요")
        self.chk_license = QCheckBox("로그인 / 라이선스 필요")
        self.ed_license = QLineEdit()
        self.ed_post = QPlainTextEdit()
        self.ed_post.setPlaceholderText("설치 후 할 일 (한 줄에 하나)")
        self.ed_post.setMaximumHeight(70)
        f2.addRow("설치 방식", self.cb_type)
        f2.addRow("설치 수단", self.cb_method)
        wrow = QHBoxLayout()
        wrow.addWidget(self.ed_winget, 1)
        self.btn_search = QPushButton("winget에서 찾기…")
        self.btn_search.setToolTip("프로그램 이름으로 검색해서 ID를 채우고 바로 검증합니다 (설치하지 않음)")
        self.btn_search.clicked.connect(self._search_winget)
        wrow.addWidget(self.btn_search)
        f2.addRow("winget ID", wrow)
        f2.addRow("VS Code 확장 ID", self.ed_ext)
        f2.addRow("설치 범위", self.cb_scope)
        f2.addRow("추가 설치 옵션", self.ed_override)
        f2.addRow("공식 다운로드 URL", self.ed_url)
        f2.addRow("", self.chk_admin)
        f2.addRow("", self.chk_license)
        f2.addRow("라이선스 메모", self.ed_license)
        f2.addRow("설치 후 설정", self.ed_post)
        vrow = QHBoxLayout()
        self.lbl_verify = QLabel()
        self.btn_verify = QPushButton("winget ID 검증")
        self.btn_verify.setToolTip("이 PC의 winget으로 패키지를 조회만 합니다 (설치하지 않음).")
        self.btn_verify.clicked.connect(self._verify)
        vrow.addWidget(self.lbl_verify, 1)
        vrow.addWidget(self.btn_verify)
        f2.addRow("패키지 검증", vrow)
        fl.addWidget(g2)

        g3 = QGroupBox("버전 선택 (선택 사항)")
        v3 = QVBoxLayout(g3)
        self.tbl_ver = QTableWidget(0, 3)
        self.tbl_ver.setHorizontalHeaderLabels(["key", "표시 이름", "winget ID"])
        self.tbl_ver.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_ver.setMaximumHeight(130)
        self.tbl_ver.itemChanged.connect(lambda *_: self._refresh_default_versions())
        v3.addWidget(self.tbl_ver)
        vr = QHBoxLayout()
        b_add = QPushButton("버전 추가")
        b_add.clicked.connect(self._ver_add)
        b_del = QPushButton("선택 버전 삭제")
        b_del.clicked.connect(lambda: self.tbl_ver.removeRow(self.tbl_ver.currentRow()))
        vr.addWidget(b_add)
        vr.addWidget(b_del)
        vr.addWidget(QLabel("기본 버전"))
        self.cb_default_ver = QComboBox()
        vr.addWidget(self.cb_default_ver, 1)
        v3.addLayout(vr)
        fl.addWidget(g3)

        g4 = QGroupBox("설치 여부 확인 방법")
        f4 = QFormLayout(g4)
        self.ed_reg = QLineEdit()
        self.ed_reg.setPlaceholderText("프로그램 추가/제거 목록 이름 (정규식). 예: ^Blender")
        self.ed_paths = QPlainTextEdit()
        self.ed_paths.setPlaceholderText(r"설치 경로 패턴 (한 줄에 하나). 예: %ProgramFiles%\Epic Games\UE_*")
        self.ed_paths.setMaximumHeight(50)
        self.lbl_other_probes = QLabel()
        f4.addRow("레지스트리 이름", self.ed_reg)
        f4.addRow("경로", self.ed_paths)
        f4.addRow("기타", self.lbl_other_probes)
        fl.addWidget(g4)
        fl.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.form_widget)
        split.addWidget(scroll)
        split.setSizes([380, 800])
        lay.addWidget(split, 1)

        bottom = QHBoxLayout()
        for text, fn in (("JSON 내보내기", self._export), ("JSON 가져오기", self._import),
                         ("최초 기본 목록 복원", self._restore), ("설치된 앱 관리(제거)…", open_installed_apps)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bottom.addWidget(b)
        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        bottom.addWidget(self.lbl_status, 1)
        b_save = QPushButton("검증 후 저장")
        b_save.setStyleSheet("font-weight: bold;")
        b_save.clicked.connect(self._save)
        b_cancel = QPushButton("닫기")
        b_cancel.clicked.connect(self.reject)
        bottom.addWidget(b_save)
        bottom.addWidget(b_cancel)
        lay.addLayout(bottom)
        self.form_widget.setEnabled(False)

    # -------------------------------------------------------------- tree
    def _programs(self) -> list[dict]:
        return self.data.setdefault("programs", [])

    def _cats(self) -> list[dict]:
        return self.data.setdefault("categories", [])

    def _rebuild_tree(self, select_key: str | None = None) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        found = None
        for c in self._cats():
            top = QTreeWidgetItem([c["name"], ""])
            top.setData(0, ROLE, ("cat", c["key"]))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.tree.addTopLevelItem(top)
            for p in self._programs():
                if p.get("category") != c["key"]:
                    continue
                it = QTreeWidgetItem(top, [p["name"] + (" ✔" if p.get("required") else ""),
                                           INSTALL_TYPE_LABEL.get(p.get("install_type"), "?")])
                it.setForeground(1, QBrush(QColor(INSTALL_TYPE_COLOR.get(p.get("install_type"), "#888"))))
                it.setData(0, ROLE, ("prog", p["key"]))
                if p["key"] == select_key:
                    found = it
            top.setExpanded(True)
        self.cb_cat.blockSignals(True)
        self.cb_cat.clear()
        for c in self._cats():
            self.cb_cat.addItem(c["name"], c["key"])
        self.cb_cat.blockSignals(False)
        self.tree.blockSignals(False)
        self.current = None
        if found:
            self.tree.setCurrentItem(found)
        else:
            self.form_widget.setEnabled(False)
        self.lbl_status.setText(f"프로그램 {len(self._programs())}개 · 카테고리 {len(self._cats())}개")

    def _find(self, key: str) -> dict | None:
        return next((p for p in self._programs() if p["key"] == key), None)

    def _selected_cat_key(self) -> str | None:
        it = self.tree.currentItem()
        if not it:
            return None
        kind, key = it.data(0, ROLE)
        if kind == "cat":
            return key
        p = self._find(key)
        return p.get("category") if p else None

    def _on_select(self, cur, _prev) -> None:
        self._commit_form()
        if cur is None:
            return
        kind, key = cur.data(0, ROLE)
        if kind != "prog":
            self.current = None
            self.form_widget.setEnabled(False)
            return
        self.current = self._find(key)
        self._load_form(self.current)

    # -------------------------------------------------------------- form
    def _load_form(self, p: dict) -> None:
        self.form_widget.setEnabled(True)
        self.lbl_key.setText(p["key"])
        self.ed_name.setText(p.get("name", ""))
        self.ed_desc.setText(p.get("description", ""))
        self.cb_cat.setCurrentIndex(max(self.cb_cat.findData(p.get("category")), 0))
        self.chk_required.setChecked(bool(p.get("required")))
        self.chk_default.setChecked(bool(p.get("default_selected", {}).get("personal")))
        self.chk_personal.setChecked(bool(p.get("available", {}).get("personal", True)))
        comp = p.get("company", {})
        self.chk_company.setChecked(bool(comp.get("candidate")))
        self.cb_approval.setCurrentIndex(max(self.cb_approval.findData(comp.get("approval", "UNVERIFIED")), 0))
        self.ed_company_note.setText(comp.get("note", ""))
        inst = p.get("installer", {})
        self.cb_type.blockSignals(True)
        self.cb_type.setCurrentIndex(max(self.cb_type.findData(p.get("install_type")), 0))
        self.cb_type.blockSignals(False)
        self.cb_method.setCurrentIndex(max(self.cb_method.findData(inst.get("method")), 0))
        self.ed_winget.setText(inst.get("winget_id") or "")
        self.ed_ext.setText(inst.get("extension_id") or "")
        self.cb_scope.setCurrentIndex(max(self.cb_scope.findData(inst.get("scope")), 0))
        self.ed_override.setText(inst.get("override") or "")
        self.ed_url.setText(p.get("official_url", ""))
        self.chk_admin.setChecked(bool(p.get("requires_admin")))
        lic = p.get("license_login", {})
        self.chk_license.setChecked(bool(lic.get("required")))
        self.ed_license.setText(lic.get("note", ""))
        self.ed_post.setPlainText("\n".join(p.get("post_install", [])))
        vers = p.get("versions") or {}
        self.tbl_ver.blockSignals(True)
        self.tbl_ver.setRowCount(0)
        for o in vers.get("options", []):
            r = self.tbl_ver.rowCount()
            self.tbl_ver.insertRow(r)
            for c, k in enumerate(("key", "label", "winget_id")):
                self.tbl_ver.setItem(r, c, QTableWidgetItem(o.get(k) or ""))
        self.tbl_ver.blockSignals(False)
        self._refresh_default_versions(vers.get("default"))
        reg = next((d for d in p.get("detect", []) if d.get("type") == "registry"), None)
        self.ed_reg.setText(reg.get("name_regex", "") if reg else "")
        pth = next((d for d in p.get("detect", []) if d.get("type") == "path"), None)
        self.ed_paths.setPlainText("\n".join(pth.get("paths", [])) if pth else "")
        others = [d for d in p.get("detect", []) if d.get("type") not in ("registry", "path")]
        self.lbl_other_probes.setText(", ".join(
            f"{d['type']}: {d.get('command') or d.get('name') or d.get('extension_id')}" for d in others) or "없음")
        self._show_verify(p)
        self._sync_fields()

    def _show_verify(self, p: dict) -> None:
        v = p.get("verification", {})
        q = v.get("package_query", "n/a")
        self.lbl_verify.setText(VERIFY_LABEL.get(q, q) + (f" ({v['checked_at']})" if v.get("checked_at") else ""))

    def _refresh_default_versions(self, want: str | None = None) -> None:
        cur = want or self.cb_default_ver.currentData()
        self.cb_default_ver.clear()
        for r in range(self.tbl_ver.rowCount()):
            k = self.tbl_ver.item(r, 0)
            if k and k.text().strip():
                lab = self.tbl_ver.item(r, 1)
                self.cb_default_ver.addItem(lab.text() if lab and lab.text() else k.text(), k.text().strip())
        idx = self.cb_default_ver.findData(cur)
        self.cb_default_ver.setCurrentIndex(max(idx, 0))

    def _ver_add(self) -> None:
        r = self.tbl_ver.rowCount()
        self.tbl_ver.insertRow(r)
        for c in range(3):
            self.tbl_ver.setItem(r, c, QTableWidgetItem(""))

    def _sync_method(self) -> None:
        t = self.cb_type.currentData()
        if t == "MANUAL":
            self.cb_method.setCurrentIndex(self.cb_method.findData("manual"))
        elif self.cb_method.currentData() == "manual":
            self.cb_method.setCurrentIndex(self.cb_method.findData("winget"))
        self._sync_fields()

    def _sync_fields(self) -> None:
        m = self.cb_method.currentData()
        for w in (self.ed_winget, self.cb_scope, self.ed_override, self.btn_verify):
            w.setEnabled(m == "winget")
        self.ed_ext.setEnabled(m == "vscode_extension")

    def _commit_form(self) -> None:
        p = self.current
        if p is None:
            return
        p["name"] = self.ed_name.text().strip()
        p["description"] = self.ed_desc.text().strip()
        p["category"] = self.cb_cat.currentData()
        p["required"] = self.chk_required.isChecked()
        p.setdefault("default_selected", {})["personal"] = self.chk_default.isChecked()
        p["default_selected"]["company"] = False  # 회사 기본 체크는 항상 끔
        p.setdefault("available", {})["personal"] = self.chk_personal.isChecked()
        comp = p.setdefault("company", {})
        comp["candidate"] = self.chk_company.isChecked()
        comp["approval"] = self.cb_approval.currentData()
        comp["note"] = self.ed_company_note.text().strip()
        p["install_type"] = self.cb_type.currentData()
        m = self.cb_method.currentData()
        inst: dict = {"method": m}
        if m == "winget":
            inst["winget_id"] = self.ed_winget.text().strip() or None
            inst["source"] = "winget"
            if self.cb_scope.currentData():
                inst["scope"] = self.cb_scope.currentData()
            if self.ed_override.text().strip():
                inst["override"] = self.ed_override.text().strip()
        elif m == "vscode_extension":
            inst["extension_id"] = self.ed_ext.text().strip()
        p["installer"] = inst
        p["official_url"] = self.ed_url.text().strip()
        p["requires_admin"] = self.chk_admin.isChecked()
        p["license_login"] = {"required": self.chk_license.isChecked(), "note": self.ed_license.text().strip()}
        p["post_install"] = [x.strip() for x in self.ed_post.toPlainText().splitlines() if x.strip()]
        opts = []
        for r in range(self.tbl_ver.rowCount()):
            vals = [(self.tbl_ver.item(r, c).text().strip() if self.tbl_ver.item(r, c) else "") for c in range(3)]
            if vals[0]:
                opts.append({"key": vals[0], "label": vals[1] or vals[0], "winget_id": vals[2] or None})
        if opts:
            p["versions"] = {**(p.get("versions") or {}), "options": opts,
                             "default": self.cb_default_ver.currentData() or opts[0]["key"]}
        else:
            p.pop("versions", None)
        detect = [d for d in p.get("detect", []) if d.get("type") not in ("registry", "path")]
        if self.ed_reg.text().strip():
            detect.insert(0, {"type": "registry", "name_regex": self.ed_reg.text().strip()})
        lines = [x.strip() for x in self.ed_paths.toPlainText().splitlines() if x.strip()]
        if lines:
            detect.append({"type": "path", "paths": lines})
        p["detect"] = detect

    # ----------------------------------------------------------- actions
    def _add(self) -> None:
        self._commit_form()
        if not self._cats():
            QMessageBox.warning(self, "카테고리 없음", "먼저 카테고리를 추가하세요.")
            return
        name, ok = QInputDialog.getText(self, "프로그램 추가", "프로그램 이름")
        if not ok or not name.strip():
            return
        key = _slug(name, {p["key"] for p in self._programs()})
        cat = self._selected_cat_key() or self._cats()[0]["key"]
        self._programs().append(store.new_program_template(key, name.strip(), cat))
        self._rebuild_tree(key)
        self.lbl_status.setText(f"'{name}' 추가됨. 설치 방식과 공식 URL을 입력한 뒤 저장하세요. "
                                "AUTO로 바꾸면 winget ID 검증 후에만 자동 설치됩니다.")

    def _duplicate(self) -> None:
        self._commit_form()
        if not self.current:
            return
        p = copy.deepcopy(self.current)
        p["key"] = _slug(p["key"] + "_copy", {x["key"] for x in self._programs()})
        p["name"] = p["name"] + " (복사본)"
        p.setdefault("company", {})["approval"] = "UNVERIFIED"
        self._programs().append(p)
        self._rebuild_tree(p["key"])

    def _delete(self) -> None:
        """저장된 설치 목록에서 영구 제거 (필수 프로그램도 가능). 실제 PC의 프로그램은 제거하지 않는다."""
        if not self.current:
            return
        key, name = self.current["key"], self.current["name"]
        users = [p for p in self._programs() if key in p.get("depends_on", [])]
        msg = (f"'{name}'을(를) 설치 목록에서 삭제할까요?\n\n"
               "· 저장하면 목록에서 영구히 빠집니다 (최초 기본 목록 복원으로 되살릴 수 있음)\n"
               "· PC에 설치된 프로그램은 제거되지 않습니다")
        if self.current.get("required"):
            msg += "\n· 필수 프로그램이지만 삭제할 수 있습니다"
        if users:
            msg += "\n· 다음 항목의 '먼저 필요한 프로그램' 연결도 함께 지웁니다: " + ", ".join(p["name"] for p in users)
        if QMessageBox.question(self, "목록에서 삭제", msg) != QMessageBox.Yes:
            return
        for p in users:
            p["depends_on"] = [d for d in p["depends_on"] if d != key]
        self.data["programs"] = [p for p in self._programs() if p["key"] != key]
        self.current = None
        self._rebuild_tree()
        self.lbl_status.setText(f"'{name}' 삭제됨. '검증 후 저장'을 눌러야 적용됩니다.")

    def _cat_add(self) -> None:
        self._commit_form()
        name, ok = QInputDialog.getText(self, "카테고리 추가", "카테고리 이름")
        if ok and name.strip():
            key = _slug(name, {c["key"] for c in self._cats()})
            self._cats().append({"key": key, "name": name.strip()})
            self._rebuild_tree(self.current["key"] if self.current else None)

    def _cat_rename(self) -> None:
        self._commit_form()
        ck = self._selected_cat_key()
        cat = next((c for c in self._cats() if c["key"] == ck), None)
        if not cat:
            return
        name, ok = QInputDialog.getText(self, "카테고리 이름 변경", "새 이름", text=cat["name"])
        if ok and name.strip():
            cat["name"] = name.strip()
            self._rebuild_tree(self.current["key"] if self.current else None)

    def _cat_delete(self) -> None:
        self._commit_form()
        ck = self._selected_cat_key()
        if not ck:
            return
        if any(p.get("category") == ck for p in self._programs()):
            QMessageBox.warning(self, "삭제할 수 없음", "프로그램이 있는 카테고리는 삭제할 수 없습니다. 먼저 다른 카테고리로 옮기세요.")
            return
        self.data["categories"] = [c for c in self._cats() if c["key"] != ck]
        self._rebuild_tree()

    def _search_winget(self, _checked=False, dialog_factory=None) -> None:
        self._commit_form()
        p = self.current
        if not p:
            return
        dlg = (dialog_factory or WingetSearchDialog)(self.winget, p.get("name", ""), self)
        if hasattr(dlg, "search") and p.get("name"):
            dlg.search()
        if not dlg.exec() or not dlg.selected:
            return
        hit = dlg.selected
        self.cb_type.setCurrentIndex(self.cb_type.findData("AUTO"))
        self.cb_method.setCurrentIndex(self.cb_method.findData("winget"))
        self.ed_winget.setText(hit.id)
        ok, out = self.winget.show(hit.id)
        cur_url = self.ed_url.text().strip()
        if ok and (not cur_url or cur_url == "https://"):
            url = homepage_from_show(out)
            if url and URL_RE.match(url):
                self.ed_url.setText(url)
        self._commit_form()
        store.mark_verified(self.current, ok)
        self._show_verify(self.current)
        self.lbl_status.setText(f"{hit.name} ({hit.id}) 선택 · 검증 {'통과' if ok else '실패'}. '검증 후 저장'을 눌러야 적용됩니다.")

    def _verify(self) -> None:
        self._commit_form()
        p = self.current
        if not p:
            return
        ids = [o.get("winget_id") for o in (p.get("versions") or {}).get("options", []) if o.get("winget_id")]
        if (p.get("installer") or {}).get("winget_id"):
            ids.insert(0, p["installer"]["winget_id"])
        if not ids:
            QMessageBox.information(self, "검증", "winget ID가 없습니다.")
            return
        if not self.winget.version():
            QMessageBox.warning(self, "검증 불가", "이 PC에서 winget을 사용할 수 없어 검증할 수 없습니다.\n"
                                "검증되지 않은 항목은 자동 설치하지 않고 수동 안내로 처리됩니다.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            results = {wid: self.winget.show(wid)[0] for wid in ids}
        finally:
            QApplication.restoreOverrideCursor()
        ok = all(results.values())
        store.mark_verified(p, ok)  # 검증한 ID 목록도 함께 기록 → 저장 후에도 유지
        self._show_verify(p)
        lines = "\n".join(f"{'✓' if v else '✗'} {k}" for k, v in results.items())
        QMessageBox.information(self, "winget ID 검증 결과", lines)

    def _export(self) -> None:
        self._commit_form()
        fn, _ = QFileDialog.getSaveFileName(self, "프로그램 목록 내보내기",
                                            str(paths.user_data_dir() / "programs_export.json"), "JSON (*.json)",
                                            options=QFileDialog.DontConfirmOverwrite)
        if not fn:
            return
        try:
            store.export_to(self.data, Path(fn))
        except FileExistsError:
            QMessageBox.warning(self, "내보내지 않음", "같은 이름의 파일이 있습니다. 다른 이름을 지정하세요.")
            return
        except ConfigError as e:
            QMessageBox.critical(self, "검증 실패", f"현재 목록에 오류가 있어 내보낼 수 없습니다.\n\n{e}")
            return
        self.lbl_status.setText(f"내보냄: {fn}")

    def _import(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(self, "프로그램 목록 가져오기", str(paths.user_data_dir()), "JSON (*.json)")
        if not fn:
            return
        try:
            data, reset = store.import_from(Path(fn), self.original)
        except ConfigError as e:
            QMessageBox.critical(self, "가져오기 실패", str(e))
            return
        self.data = data
        self.current = None
        self._rebuild_tree()
        note = f" 회사 승인 초기화 {len(reset)}개." if reset else ""
        self.lbl_status.setText(f"가져옴: {fn}. '검증 후 저장'을 눌러야 적용됩니다.{note}")

    def _restore(self) -> None:
        if QMessageBox.question(self, "최초 기본 목록 복원",
                                "기본 제공 목록으로 되돌릴까요? 저장하면 현재 목록은 백업 후 교체됩니다.") != QMessageBox.Yes:
            return
        self.data = store.load_defaults_dict()
        self.current = None
        self._rebuild_tree()
        self.lbl_status.setText("기본 목록을 불러왔습니다. '검증 후 저장'을 눌러야 적용됩니다.")

    def _save(self) -> None:
        self._commit_form()
        for p in self._programs():
            if not p.get("name"):
                QMessageBox.critical(self, "검증 실패", f"{p['key']}: 이름이 비어 있습니다.")
                return
        try:
            parse_catalog(copy.deepcopy(self.data))
        except ConfigError as e:
            QMessageBox.critical(self, "검증 실패", f"저장하지 않았습니다.\n\n{e}")
            return
        preview = copy.deepcopy(self.data)
        reset = store.protect_company_approval(preview, self.original)
        cat = parse_catalog(preview)
        unverified = [p.name for p in cat.programs
                      if p.installer.get("method") == "winget" and not p.package_verified]
        msg = []
        if reset:
            msg.append(f"설치 정보가 바뀐 {len(reset)}개는 회사 승인이 '승인 확인 전'으로 돌아갑니다.")
        if unverified:
            msg.append(f"winget ID 미검증 {len(unverified)}개({', '.join(unverified[:5])}…)는 자동 설치하지 않고 수동 안내로 처리됩니다.")
        if msg and QMessageBox.question(self, "저장 확인", "\n".join(msg) + "\n\n저장할까요?") != QMessageBox.Yes:
            return
        try:
            _, backup = store.save_active(self.data, previous=self.original)
        except (ConfigError, OSError) as e:
            QMessageBox.critical(self, "저장 실패", str(e))
            return
        self.saved = True
        self.backup_path = backup
        QMessageBox.information(self, "저장됨", "프로그램 목록을 저장했습니다." + (f"\n이전 목록 백업: {backup}" if backup else ""))
        self.accept()

