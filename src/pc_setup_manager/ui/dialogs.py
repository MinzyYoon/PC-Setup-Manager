"""실행 계획 확인 창, 회사 승인 상태 편집 창."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout)

from ..core.actions import Check, Plan, Status
from ..core.installer import open_url
from ..core.config import APPROVAL_VALUES, Program
from .theme import APPROVAL_LABEL, INSTALL_TYPE_COLOR

CHECK_LABEL = {Check.TODO: "새로 생성", Check.DONE: "건너뜀 (이미 있음)", Check.CONFLICT: "실행 안 함 (이름 충돌)"}
CHECK_COLOR = {Check.TODO: "#2e9d5b", Check.DONE: "#8a8f98", Check.CONFLICT: "#d0453a"}


class PlanDialog(QDialog):
    """실행 전 변경 사항 확인. confirm=False면 미리보기 전용."""

    def __init__(self, folder_plan: Plan, install_plan: Plan, mode: str, confirm: bool, env_text: str = "",
                 parent=None, ok_text: str = "설치 시작"):
        super().__init__(parent)
        self.setWindowTitle("실행 계획 확인" if confirm else "실행 계획 미리보기")
        self.resize(980, 680)
        lay = QVBoxLayout(self)

        todo, done, conflict = (folder_plan.count(Check.TODO), folder_plan.count(Check.DONE),
                                folder_plan.count(Check.CONFLICT))
        notes = "".join(f"<br>· {n}" for n in folder_plan.notes)
        head = QLabel(f"<b>1. {folder_plan.title}</b> — 새로 생성 {todo}개 · 건너뜀 {done}개 · 충돌 {conflict}개"
                      "<br>기존 파일과 폴더는 삭제하거나 덮어쓰지 않습니다." + notes)
        head.setWordWrap(True)
        lay.addWidget(head)

        t = QTableWidget(len(folder_plan.items), 3)
        t.setHorizontalHeaderLabels(["작업", "경로", "상태"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        for r, item in enumerate(folder_plan.items):
            kind = {"folder": "폴더", "file": "파일", "copy": "복사"}.get(item.action.category, item.action.category)
            t.setItem(r, 0, QTableWidgetItem(kind))
            t.setItem(r, 1, QTableWidgetItem(str(getattr(item.action, "path", item.action.id))))
            extra = item.check_message if item.check is Check.CONFLICT or item.action.category == "copy" else ""
            s = QTableWidgetItem(CHECK_LABEL[item.check] + (f" - {extra}" if extra else ""))
            s.setForeground(QBrush(QColor(CHECK_COLOR[item.check])))
            t.setItem(r, 2, s)
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        t.resizeColumnsToContents()
        lay.addWidget(t, 3)

        n_install = sum(1 for i in install_plan.items if i.check is Check.TODO
                        and i.action.program.install_type != "MANUAL")
        n_manual = sum(1 for i in install_plan.items if i.action.program.install_type == "MANUAL")
        lay.addWidget(QLabel(f"<b>2. 프로그램 {len(install_plan.items)}개</b> — 설치 시도 {n_install}개 · "
                             f"수동 안내 {n_manual}개 · 기존 설치됨 {install_plan.count(Check.DONE)}개"
                             + (f"<br>{env_text}" if env_text else "")
                             + "<br>설치 프로그램이 관리자 권한(UAC)을 요청하면 Windows 확인 창이 뜹니다. "
                               "하나가 실패해도 다음 프로그램으로 계속 진행합니다."
                             + "".join(f"<br>· {n}" for n in install_plan.notes)))
        pt = QTableWidget(len(install_plan.items), 4)
        pt.setHorizontalHeaderLabels(["프로그램", "계획", "버전", "참고"])
        pt.verticalHeader().setVisible(False)
        pt.setEditTriggers(QTableWidget.NoEditTriggers)
        for r, item in enumerate(install_plan.items):
            p = item.action.program
            pt.setItem(r, 0, QTableWidgetItem(p.name))
            plan_txt = item.check_message
            if item.check is Check.TODO and p.installer.get("method") == "winget":
                plan_txt += f" ({item.action.winget_id})"
            c = QTableWidgetItem(plan_txt)
            c.setForeground(QBrush(QColor(INSTALL_TYPE_COLOR.get(p.install_type, "#888") if item.check is Check.TODO
                                          else CHECK_COLOR[Check.DONE])))
            pt.setItem(r, 1, c)
            pt.setItem(r, 2, QTableWidgetItem(item.action.version_label()))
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
        lay.addWidget(pt, 3)

        if confirm:
            box = QDialogButtonBox()
            box.addButton(ok_text, QDialogButtonBox.AcceptRole)
            box.addButton("취소", QDialogButtonBox.RejectRole)
        else:
            box = QDialogButtonBox(QDialogButtonBox.Close)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)


RESULT_ORDER = [Status.SUCCESS, Status.FAILED, Status.ALREADY_EXISTS, Status.MANUAL_REQUIRED, Status.NEEDS_SETUP,
                Status.CANCELLED]
RESULT_LABEL = {Status.SUCCESS: "성공", Status.FAILED: "실패", Status.ALREADY_EXISTS: "기존 설치됨",
                Status.MANUAL_REQUIRED: "수동 설치 필요", Status.NEEDS_SETUP: "추가 설정 필요",
                Status.CANCELLED: "취소됨"}
RESULT_COLOR = {Status.SUCCESS: "#2e9d5b", Status.FAILED: "#d0453a", Status.ALREADY_EXISTS: "#8a8f98",
                Status.MANUAL_REQUIRED: "#4a7bd0", Status.NEEDS_SETUP: "#d08a1c", Status.CANCELLED: "#8a8f98"}


class ResultDialog(QDialog):
    """설치 결과: 성공 / 실패 / 기존 설치됨 / 수동 설치 필요 / 추가 설정 필요."""

    RETRY = 2

    def __init__(self, items: list, folder_summary: str, parent=None, launcher=None):
        super().__init__(parent)
        self.setWindowTitle("설치 결과")
        self.resize(1000, 640)
        lay = QVBoxLayout(self)
        items = sorted(items, key=lambda i: RESULT_ORDER.index(i.result.status))
        cnt = {s: sum(1 for i in items if i.result.status is s) for s in RESULT_ORDER}
        reboot = sum(1 for i in items if i.result.needs_reboot)
        summary = " · ".join(f"<span style='color:{RESULT_COLOR[s]}'>{RESULT_LABEL[s]} {cnt[s]}</span>"
                             for s in RESULT_ORDER[:5])
        head = QLabel(f"<b>{summary}</b>" + (f" · <b style='color:#d0453a'>재부팅 필요 {reboot}</b>" if reboot else "")
                      + f"<br>폴더: {folder_summary}")
        head.setWordWrap(True)
        lay.addWidget(head)

        t = QTableWidget(len(items), 6)
        t.setHorizontalHeaderLabels(["결과", "프로그램", "버전 / 경로", "내용", "다음 할 일", "실행"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        for r, item in enumerate(items):
            res = item.result
            p = item.action.program
            lab = RESULT_LABEL[res.status] + (" ⟳재부팅" if res.needs_reboot else "")
            c = QTableWidgetItem(lab)
            c.setForeground(QBrush(QColor(RESULT_COLOR[res.status])))
            t.setItem(r, 0, c)
            t.setItem(r, 1, QTableWidgetItem(p.name))
            vp = " · ".join(x for x in (res.details.get("version", ""), res.details.get("path", "")) if x)
            t.setItem(r, 2, QTableWidgetItem(vp))
            msg = QTableWidgetItem(res.message)
            if res.details.get("output"):
                msg.setToolTip(res.details["output"])
            t.setItem(r, 3, msg)
            if res.status is Status.MANUAL_REQUIRED and p.official_url:
                btn = QPushButton("공식 페이지 열기")
                btn.clicked.connect(lambda _=False, u=p.official_url: open_url(u))
                t.setCellWidget(r, 4, btn)
            elif res.status is Status.NEEDS_SETUP or (res.status is Status.SUCCESS and p.post_install):
                todo = QTableWidgetItem(" / ".join(p.post_install))
                todo.setToolTip("\n".join("☐ " + x for x in p.post_install))
                t.setItem(r, 4, todo)
            if launcher and res.status in (Status.SUCCESS, Status.ALREADY_EXISTS, Status.NEEDS_SETUP):
                run = QPushButton("실행")
                run.clicked.connect(lambda _=False, k=p.key: launcher(k))
                t.setCellWidget(r, 5, run)
        t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        t.resizeColumnsToContents()
        t.setColumnWidth(4, 260)
        lay.addWidget(t)

        box = QDialogButtonBox()
        self.n_failed = cnt[Status.FAILED] + cnt[Status.CANCELLED]
        if self.n_failed:
            retry = box.addButton(f"실패 항목 재시도 ({self.n_failed})", QDialogButtonBox.ActionRole)
            retry.clicked.connect(lambda: self.done(self.RETRY))
        box.addButton("닫기", QDialogButtonBox.RejectRole)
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


class SelectionDialog(QDialog):
    """지금 선택한 프로그램을 한눈에 보여주는 창 (아무것도 바꾸지 않음).
    groups: [(묶음 이름, 색, [(이름, 버전, 분류, 용량 문자열)])]"""

    def __init__(self, groups, summary: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("선택한 프로그램")
        self.resize(640, 620)
        lay = QVBoxLayout(self)
        head = QLabel(summary)
        head.setWordWrap(True)
        lay.addWidget(head)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["프로그램", "버전", "분류", "예상 용량"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.NoSelection)
        self.tree.setFocusPolicy(Qt.NoFocus)
        lines = []
        for title, color, rows in groups:
            if not rows:
                continue
            g = QTreeWidgetItem([f"{title} ({len(rows)}개)"])
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            if color:
                g.setForeground(0, QBrush(QColor(color)))
            self.tree.addTopLevelItem(g)
            g.setFirstColumnSpanned(True)
            lines.append(f"[{title}] {len(rows)}개")
            for name, ver, cat, size in rows:
                self.tree.addTopLevelItem(QTreeWidgetItem(["    " + name, ver, cat, size]))
                lines.append(f"- {name}" + (f" ({ver})" if ver else ""))
            lines.append("")
        if not lines:
            self.tree.addTopLevelItem(QTreeWidgetItem(["선택한 프로그램이 없습니다."]))
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            self.tree.resizeColumnToContents(c)
        lay.addWidget(self.tree, 1)
        self.text = "\n".join(lines).strip()
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("닫기")
        copy = bb.addButton("목록 복사", QDialogButtonBox.ActionRole)
        copy.setToolTip("메모장이나 메신저에 붙여 넣을 수 있게 텍스트로 복사합니다.")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.text))
        copy.setEnabled(bool(self.text))
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class InstallProgressDialog(QDialog):
    """설치 진행 체크리스트 창 (모달 아님). 설치할 프로그램만 나열하고 하나씩 끝날 때마다 표시를 바꾼다.
    rows: [(key, 이름)]. 닫아도 설치는 계속되고, 메인 화면 '진행 상태' 카드를 누르면 다시 열린다."""

    MARK = {"wait": ("○  대기", "#8a8f98"), "run": ("▶  설치 중…", "#2f7de1")}
    DONE = {Status.SUCCESS: ("✔  완료", "#16a34a"), Status.ALREADY_EXISTS: ("✔  이미 설치됨", "#16a34a"),
            Status.FAILED: ("✖  실패", "#dc2626"), Status.MANUAL_REQUIRED: ("↗  직접 설치", "#6366f1"),
            Status.NEEDS_SETUP: ("✔  완료 (추가 설정)", "#d97706"), Status.CANCELLED: ("–  취소", "#8a8f98")}

    def __init__(self, rows, skipped: int = 0, on_stop=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("설치 진행")
        self.setModal(False)
        self.resize(520, 560)
        lay = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["프로그램", "상태", "걸린 시간"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QTreeWidget.NoSelection)
        self.tree.setFocusPolicy(Qt.NoFocus)
        self.items: dict[str, QTreeWidgetItem] = {}
        for key, name in rows:
            it = QTreeWidgetItem([name, "", ""])
            self.tree.addTopLevelItem(it)
            self.items[key] = it
            self._set(it, *self.MARK["wait"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        self.note = QLabel(f"이미 설치된 {skipped}개는 건너뜁니다." if skipped else "")
        self.note.setStyleSheet("color: gray;")
        lay.addWidget(self.note)
        bb = QDialogButtonBox()
        self.btn_stop = bb.addButton("중지", QDialogButtonBox.ActionRole)
        self.btn_stop.setToolTip("지금 설치 중인 프로그램이 끝나면 멈춥니다.")
        if on_stop:
            self.btn_stop.clicked.connect(on_stop)
        self.btn_close = bb.addButton("창 닫기", QDialogButtonBox.RejectRole)
        self.btn_close.setToolTip("창만 닫혀요. 설치는 계속되고, '진행 상태' 카드를 누르면 다시 열려요.")
        bb.rejected.connect(self.hide)
        lay.addWidget(bb)
        self.total, self.done, self.failed = len(rows), 0, 0
        self._started: dict[str, float] = {}
        self._update_head()

    @staticmethod
    def _set(it, text, color):
        it.setText(1, text)
        it.setForeground(1, QBrush(QColor(color)))

    def _update_head(self, finished: bool = False):
        if finished:
            txt = f"<b>설치 끝 · {self.done} / {self.total}</b>"
        else:
            txt = f"<b>설치 중 · {self.done} / {self.total}</b>"
        if self.failed:
            txt += f"  <span style='color:#dc2626'>실패 {self.failed}</span>"
        self.head.setText(txt)

    def set_running(self, key: str, now: float) -> None:
        it = self.items.get(key)
        if it is not None:
            self._started[key] = now
            self._set(it, *self.MARK["run"])
            self.tree.scrollToItem(it)

    def set_done(self, key: str, status, now: float) -> None:
        it = self.items.get(key)
        if it is None:
            return
        self._set(it, *self.DONE.get(status, (str(getattr(status, "value", status)), "#888")))
        if key in self._started:
            sec = int(now - self._started[key])
            it.setText(2, f"{sec // 60}분 {sec % 60:02d}초" if sec >= 60 else f"{sec}초")
        self.done += 1
        self.failed += status is Status.FAILED
        self._update_head()

    def finish(self) -> None:
        for it in self.items.values():
            if it.text(1) in (self.MARK["wait"][0], self.MARK["run"][0]):
                self._set(it, *self.DONE[Status.CANCELLED])
        self.btn_stop.setEnabled(False)
        self.btn_close.setText("닫기")
        self._update_head(finished=True)
