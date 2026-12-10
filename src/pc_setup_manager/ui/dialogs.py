"""실행 계획 확인 창, 회사 승인 상태 편집 창."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from ..core.actions import Check, Plan
from ..core.config import APPROVAL_VALUES, Program
from .theme import APPROVAL_LABEL, INSTALL_TYPE_LABEL

CHECK_LABEL = {Check.TODO: "새로 생성", Check.DONE: "건너뜀 (이미 있음)", Check.CONFLICT: "실행 안 함 (이름 충돌)"}
CHECK_COLOR = {Check.TODO: "#2e9d5b", Check.DONE: "#8a8f98", Check.CONFLICT: "#d0453a"}


class PlanDialog(QDialog):
    """실행 전 변경 사항 확인. confirm=False면 미리보기 전용."""

    def __init__(self, plan: Plan, programs: list[tuple[Program, str | None]], mode: str,
                 confirm: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("실행 계획 확인" if confirm else "실행 계획 미리보기")
        self.resize(900, 620)
        lay = QVBoxLayout(self)

        todo, done, conflict = plan.count(Check.TODO), plan.count(Check.DONE), plan.count(Check.CONFLICT)
        head = QLabel(f"<b>{plan.title}</b><br>새로 생성 {todo}개 · 건너뜀 {done}개 · 충돌 {conflict}개"
                      "<br>기존 파일과 폴더는 삭제하거나 덮어쓰지 않습니다.")
        head.setWordWrap(True)
        lay.addWidget(head)

        t = QTableWidget(len(plan.items), 3)
        t.setHorizontalHeaderLabels(["작업", "경로", "상태"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        for r, item in enumerate(plan.items):
            kind = "폴더" if item.action.category == "folder" else "파일"
            t.setItem(r, 0, QTableWidgetItem(kind))
            t.setItem(r, 1, QTableWidgetItem(str(getattr(item.action, "path", item.action.id))))
            s = QTableWidgetItem(CHECK_LABEL[item.check] + (f" - {item.check_message}" if item.check is Check.CONFLICT else ""))
            s.setForeground(QBrush(QColor(CHECK_COLOR[item.check])))
            t.setItem(r, 2, s)
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        t.resizeColumnsToContents()
        lay.addWidget(t, 3)

        lay.addWidget(QLabel(f"<b>선택한 프로그램 {len(programs)}개</b> — 설치는 B단계에서 연결됩니다. "
                             "이번 실행에서는 프로그램을 설치하지 않습니다."))
        pt = QTableWidget(len(programs), 4)
        pt.setHorizontalHeaderLabels(["프로그램", "설치 방식", "버전", "참고"])
        pt.verticalHeader().setVisible(False)
        pt.setEditTriggers(QTableWidget.NoEditTriggers)
        for r, (p, ver) in enumerate(programs):
            pt.setItem(r, 0, QTableWidgetItem(p.name))
            pt.setItem(r, 1, QTableWidgetItem(INSTALL_TYPE_LABEL[p.install_type]))
            vlabel = next((v.label for v in p.versions if v.key == ver), "")
            pt.setItem(r, 2, QTableWidgetItem(vlabel))
            notes = []
            if p.requires_admin:
                notes.append("관리자 권한")
            if p.license_login.get("required"):
                notes.append(p.license_login.get("note") or "로그인/라이선스")
            if mode == "company" and p.company_note:
                notes.append(p.company_note)
            pt.setItem(r, 3, QTableWidgetItem(" · ".join(notes)))
        pt.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        pt.resizeColumnsToContents()
        lay.addWidget(pt, 2)

        if confirm:
            box = QDialogButtonBox()
            ok = box.addButton("폴더 생성 실행" if todo else "확인 (변경 없음)", QDialogButtonBox.AcceptRole)
            ok.setEnabled(True)
            box.addButton("취소", QDialogButtonBox.RejectRole)
        else:
            box = QDialogButtonBox(QDialogButtonBox.Close)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)


class ApprovalDialog(QDialog):
    """회사 사용 후보 프로그램의 승인 상태 편집 (사용자 설정 파일에만 저장)."""

    def __init__(self, programs: list[Program], parent=None):
        super().__init__(parent)
        self.setWindowTitle("회사 승인 상태 편집")
        self.resize(860, 640)
        self.programs = [p for p in programs if p.company_candidate]
        lay = QVBoxLayout(self)
        info = QLabel("사내 보안 정책과 라이선스를 확인한 프로그램만 '승인됨'으로 바꾸세요. "
                      "'승인됨' 항목만 회사 모드에서 선택할 수 있습니다.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.table = QTableWidget(len(self.programs), 3)
        self.table.setHorizontalHeaderLabels(["프로그램", "승인 상태", "확인할 사항"])
        self.table.verticalHeader().setVisible(False)
        self.combos: dict[str, QComboBox] = {}
        for r, p in enumerate(self.programs):
            it = QTableWidgetItem(p.name)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 0, it)
            cb = QComboBox()
            for v in APPROVAL_VALUES:
                cb.addItem(APPROVAL_LABEL[v], v)
            cb.setCurrentIndex(APPROVAL_VALUES.index(p.company_approval))
            self.table.setCellWidget(r, 1, cb)
            self.combos[p.key] = cb
            note = p.company_note or (p.license_login.get("note") or "")
            n = QTableWidgetItem(note)
            n.setFlags(n.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 2, n)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.resizeColumnsToContents()
        lay.addWidget(self.table)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Save).setText("저장")
        box.button(QDialogButtonBox.Cancel).setText("취소")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

    def values(self) -> dict[str, str]:
        return {k: cb.currentData() for k, cb in self.combos.items()}
