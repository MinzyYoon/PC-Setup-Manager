"""실행 계획 확인 창, 회사 승인 상태 편집 창."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QProgressBar, QPushButton,
                               QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
                               QHBoxLayout, QVBoxLayout, QWidget)

from ..core.actions import Check, Plan, Status
from ..core.installer import STALE_RECORD_MSG, open_url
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


# ----------------------------------------------------------------------------- 설치 창 (진행 + 결과)
STATE_TEXT = {"wait": ("대기", "#8a8f98"), "run": ("설치 중", "#2f7de1")}
DONE_TEXT = {Status.SUCCESS: ("완료", "#16a34a"), Status.NEEDS_SETUP: ("완료 · 할 일 있음", "#d97706"),
             Status.ALREADY_EXISTS: ("이미 설치됨", "#8a8f98"), Status.FAILED: ("실패", "#dc2626"),
             Status.MANUAL_REQUIRED: ("직접 설치", "#6366f1"), Status.CANCELLED: ("취소", "#8a8f98")}
COLS = ["프로그램", "상태", "진행", "걸린 시간", "버전", "경로", "다음 할 일", ""]
C_NAME, C_STATE, C_BAR, C_TIME, C_VER, C_PATH, C_TODO, C_ACT = range(8)


_ICONS: dict = {}


def _check_icon(color: str | None):
    """완료 항목 앞의 체크 아이콘. color=None이면 같은 크기의 빈 아이콘 (글자 위치를 맞추기 위함)."""
    from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap
    if color in _ICONS:
        return _ICONS[color]
    pm = QPixmap(28, 28)
    pm.fill(Qt.transparent)
    if color:
        qp = QPainter(pm)
        qp.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(color), 3.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        qp.setPen(pen)
        qp.drawPolyline([QPointF(6, 15), QPointF(11.5, 20.5), QPointF(22, 8)])
        qp.end()
    _ICONS[color] = QIcon(pm)
    return _ICONS[color]


def result_row(item) -> dict:
    """실행 결과 항목 → 저장·표시용 dict."""
    p, r = item.action.program, item.result
    return {"key": p.key, "name": p.name, "status": r.status.value if r else "wait",
            "message": r.message if r else "", "output": (r.details.get("output", "") if r else "")[-4000:],
            "version": r.details.get("version", "") if r else "", "path": r.details.get("path", "") if r else "",
            "todo": list(p.post_install) if r and (r.status is Status.NEEDS_SETUP or
                                                    (r.status is Status.SUCCESS and p.post_install)) else [],
            "url": p.official_url or "", "seconds": None}


class InstallDialog(QDialog):
    """설치 창 하나로 진행과 결과를 함께 보여준다 (모달 아님).
    - 설치 중: 새로 설치할 프로그램만, 대기 → 설치 중(진행 막대) → ✔ 완료 / 실패 / 직접 설치
    - 끝나면: 같은 창에 버전·경로·다음 할 일·실행/공식 페이지 버튼, 실패 항목 재시도. 이미 설치된 항목은 맨 아래
    - 저장된 결과(rows)로 다시 열 수도 있다 (view_only)."""

    def __init__(self, rows: list[dict], skipped: list[dict] | None = None, on_stop=None, launcher=None,
                 parent=None, finished_at: str = "", guide_opener=None, guide_count=None):
        super().__init__(parent)
        self.setWindowTitle("설치")
        self.guide_opener, self.guide_count = guide_opener, guide_count
        self.setModal(False)
        self.resize(620, 600)
        self.launcher, self.on_retry = launcher, None
        self.rows = [dict(r) for r in rows]
        self.skipped = [dict(r) for r in (skipped or [])]
        lay = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setColumnHidden(C_TIME, True)  # 걸린 시간은 표에 보이지 않고 상태 칸 툴팁에만
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(14, 14))
        lay.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setStyleSheet("color: gray;")
        lay.addWidget(self.note)
        self.bb = QDialogButtonBox()
        self.btn_retry = self.bb.addButton("실패 항목 재시도", QDialogButtonBox.ActionRole)
        self.btn_retry.hide()
        self.btn_retry.clicked.connect(lambda: self.on_retry and self.on_retry())
        self.btn_stop = self.bb.addButton("중지", QDialogButtonBox.ActionRole)
        self.btn_stop.setToolTip("지금 설치 중인 프로그램이 끝나면 멈춥니다.")
        if on_stop:
            self.btn_stop.clicked.connect(on_stop)
        self.btn_close = self.bb.addButton("창 닫기", QDialogButtonBox.RejectRole)
        self.btn_close.setToolTip("창만 닫혀요. 설치는 계속되고, '진행 상태' 카드를 누르면 다시 열려요.")
        self.bb.rejected.connect(self.hide)
        lay.addWidget(self.bb)
        self._index = {r["key"]: i for i, r in enumerate(self.rows)}
        self._started: dict[str, float] = {}
        self._bar: QProgressBar | None = None
        self._bar_key = ""
        self.finished = False
        self._fill_rows()
        self._set_mode(False)
        if self.skipped:
            self.note.setText(f"이미 설치된 {len(self.skipped)}개는 건너뜁니다.")
        self._update_head()
        if finished_at:  # 저장된 결과 다시 보기
            self.finish(finished_at=finished_at)

    # ---- 표시
    def _fill_rows(self) -> None:
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            self.table.setItem(i, C_NAME, QTableWidgetItem(r["name"]))
            for c in (C_STATE, C_TIME, C_VER, C_PATH, C_TODO):
                self.table.setItem(i, c, QTableWidgetItem(""))
            self._paint(i)

    def _paint(self, i: int) -> None:
        r = self.rows[i]
        st = r["status"]
        text, color = STATE_TEXT.get(st) or DONE_TEXT.get(Status(st), (st, "#888"))
        it = self.table.item(i, C_STATE)
        it.setText(text)
        it.setForeground(QBrush(QColor(color)))
        done_ok = st in (Status.SUCCESS.value, Status.NEEDS_SETUP.value)
        it.setIcon(_check_icon(color if done_ok else None))  # 체크가 없는 줄도 같은 자리를 비워 글자 위치를 맞춤
        tip = ""
        if r.get("message") and st not in ("wait", "run"):
            tip = r["message"] + (("\n\n" + r["output"][-1500:]) if r.get("output") else "")
        sec = r.get("seconds")
        took = "" if sec is None else (f"{sec // 60}분 {sec % 60:02d}초" if sec >= 60 else f"{sec}초")
        self.table.item(i, C_TIME).setText(took)
        it.setToolTip("\n".join(x for x in (tip, f"걸린 시간 {took}" if took else "") if x))
        self.table.item(i, C_VER).setText(r.get("version", ""))
        self.table.item(i, C_PATH).setText(r.get("path", ""))
        self.table.item(i, C_PATH).setToolTip(r.get("path", ""))
        todo = r.get("todo") or []
        t = self.table.item(i, C_TODO)
        if st == Status.FAILED.value:
            t.setText(r.get("message", ""))
            t.setForeground(QBrush(QColor("#dc2626")))
        elif st == Status.MANUAL_REQUIRED.value and not todo:
            t.setText(r.get("message", ""))
        else:
            t.setText(" / ".join(todo))
        t.setToolTip("\n".join("☐ " + x for x in todo) if todo else t.text())

    def _set_mode(self, done: bool) -> None:
        """설치 중에는 진행 관련 열만, 끝나면 결과 열을 보여준다."""
        for c in (C_BAR,):
            self.table.setColumnHidden(c, done)
        for c in (C_VER, C_PATH, C_TODO, C_ACT):
            self.table.setColumnHidden(c, not done)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        if done:
            h.setSectionResizeMode(C_TODO, QHeaderView.Stretch)
            self.table.resizeColumnsToContents()
            self.table.setColumnWidth(C_PATH, min(self.table.columnWidth(C_PATH), 320))
            self.table.setColumnWidth(C_TODO, 260)
        else:
            h.setSectionResizeMode(C_NAME, QHeaderView.Stretch)
            self.table.setColumnWidth(C_STATE, 150)
            self.table.setColumnWidth(C_BAR, 180)

    def _update_head(self) -> None:
        done = sum(1 for r in self.rows if r["status"] not in ("wait", "run"))
        failed = sum(1 for r in self.rows if r["status"] == Status.FAILED.value)
        total = len(self.rows)
        if self.finished:
            c = Counter(r["status"] for r in self.rows)
            parts = [f"<span style='color:#16a34a'>완료 {c[Status.SUCCESS.value] + c[Status.NEEDS_SETUP.value]}</span>"]
            if failed:
                parts.append(f"<span style='color:#dc2626'>실패 {failed}</span>")
            if c[Status.MANUAL_REQUIRED.value]:
                parts.append(f"<span style='color:#6366f1'>직접 설치 {c[Status.MANUAL_REQUIRED.value]}</span>")
            if c[Status.CANCELLED.value]:
                parts.append(f"취소 {c[Status.CANCELLED.value]}")
            if self.skipped:
                parts.append(f"<span style='color:#8a8f98'>이미 설치됨 {len(self.skipped)}</span>")
            txt = "<b>설치 끝</b>  " + " · ".join(parts)
        else:
            txt = f"<b>설치 중 · {done} / {total}</b>" + (f"  <span style='color:#dc2626'>실패 {failed}</span>"
                                                       if failed else "")
        self.head.setText(txt)

    # ---- 진행 갱신
    def set_running(self, key: str, now: float) -> None:
        i = self._index.get(key)
        if i is None:
            return
        self._started[key] = now
        self.rows[i]["status"] = "run"
        self._paint(i)
        box = QWidget()
        bl = QHBoxLayout(box)
        bl.setContentsMargins(4, 0, 8, 0)
        bar = QProgressBar()
        bar.setRange(0, 0)  # 진행률을 모를 때는 움직이는 막대
        bar.setTextVisible(False)
        bar.setFixedHeight(8)
        bl.addWidget(bar, 0, Qt.AlignVCenter)
        self._clear_bar()
        self.table.setCellWidget(i, C_BAR, box)
        self._bar, self._bar_key = bar, key
        self.table.scrollToItem(self.table.item(i, C_NAME))
        self._update_head()

    def _clear_bar(self) -> None:
        if self._bar_key and self._bar_key in self._index:
            i = self._index[self._bar_key]
            w = self.table.cellWidget(i, C_BAR)
            if w is not None:
                w.hide()
            self.table.removeCellWidget(i, C_BAR)
        self._bar, self._bar_key = None, ""

    def set_progress(self, pct) -> None:
        """현재 설치 중인 항목의 다운로드 진행률. 다운로드가 끝나면(100) 설치 단계라 다시 움직이는 막대로."""
        if self._bar is None:
            return
        if pct is None or pct >= 100:
            self._bar.setRange(0, 0)
        else:
            self._bar.setRange(0, 100)
            self._bar.setValue(int(pct))

    def set_done(self, key: str, row: dict, now: float) -> None:
        i = self._index.get(key)
        if i is None:
            return
        if key in self._started:
            row["seconds"] = int(now - self._started[key])
        self.rows[i] = row
        if self._bar_key == key:
            self._clear_bar()
        self._paint(i)
        self._update_head()

    def finish(self, finished_at: str = "") -> None:
        self.finished = True
        self._clear_bar()
        for r in self.rows:
            if r["status"] in ("wait", "run"):
                r["status"] = Status.CANCELLED.value
        # 이미 설치된 항목은 맨 아래에 회색으로
        self.rows += self.skipped
        # 결과는 묶음별로: 완료 → 실패 → 직접 설치 → 이미 설치됨
        order = [Status.SUCCESS.value, Status.NEEDS_SETUP.value, Status.FAILED.value, Status.CANCELLED.value,
                 Status.MANUAL_REQUIRED.value, Status.ALREADY_EXISTS.value]
        self.rows.sort(key=lambda r: order.index(r["status"]) if r["status"] in order else len(order))
        self._index = {r["key"]: i for i, r in enumerate(self.rows)}
        self._fill_rows()
        for i, r in enumerate(self.rows):
            self._add_action(i, r)
        self.note.setText((f"마지막 설치: {finished_at}  ·  " if finished_at else "")
                          + "결과는 더보기 > '지난 설치 결과'에서 다시 볼 수 있어요.")
        self.btn_stop.hide()
        self.btn_close.setText("닫기")
        n_failed = sum(1 for r in self.rows if r["status"] in (Status.FAILED.value, Status.CANCELLED.value))
        if n_failed and self.on_retry is not None:
            self.btn_retry.setText(f"실패 항목 재시도 ({n_failed})")
            self.btn_retry.show()
        self._set_mode(True)
        self._update_head()
        self.resize(max(self.width(), 1100), self.height())

    def set_retry(self, cb) -> None:
        self.on_retry = cb
        n_failed = sum(1 for r in self.rows if r["status"] in (Status.FAILED.value, Status.CANCELLED.value))
        if self.finished and n_failed:
            self.btn_retry.setText(f"실패 항목 재시도 ({n_failed})")
            self.btn_retry.show()

    def _add_action(self, i: int, r: dict) -> None:
        st = r["status"]
        btns: list[QPushButton] = []
        ok = st in (Status.SUCCESS.value, Status.NEEDS_SETUP.value, Status.MANUAL_REQUIRED.value)
        n = self.guide_count(r["key"]) if (self.guide_opener and self.guide_count and ok) else 0
        if n:
            g = QPushButton(f"설치 {n}단계" if st == Status.MANUAL_REQUIRED.value else f"할 일 {n}단계")
            g.setObjectName("guide")
            g.setToolTip("설치하고 쓰기까지 해야 할 일을 단계별로 보여줘요 (사이트 열기·명령 복사·터미널 열기 버튼 포함)")
            g.clicked.connect(lambda _=False, k=r["key"]: self.guide_opener(k))
            btns.append(g)
        if r.get("message") == STALE_RECORD_MSG:
            a = QPushButton("설치된 앱 열기")
            a.setToolTip("Windows 설정의 '설치된 앱'을 엽니다. 남은 기록을 제거한 뒤 다시 설치하세요.")
            a.clicked.connect(lambda: _open_installed_apps())
            btns.append(a)
        if st == Status.MANUAL_REQUIRED.value and r.get("url"):
            b = QPushButton("공식 페이지")
            b.clicked.connect(lambda _=False, u=r["url"]: open_url(u))
            btns.append(b)
        elif self.launcher and st in (Status.SUCCESS.value, Status.ALREADY_EXISTS.value, Status.NEEDS_SETUP.value):
            b = QPushButton("실행")
            b.clicked.connect(lambda _=False, k=r["key"]: self.launcher(k))
            btns.append(b)
        if not btns:
            return
        box = QWidget()
        bl = QHBoxLayout(box)
        bl.setContentsMargins(2, 0, 2, 0)
        bl.setSpacing(4)
        bl.addStretch(1)
        for b in btns:
            bl.addWidget(b)
        self.table.setCellWidget(i, C_ACT, box)


# ----------------------------------------------------------------------------- 설치 후 할 일 안내
class GuideDialog(QDialog):
    """설치 후 할 일을 번호 붙은 단계로 보여준다. 단계마다 체크(기억됨)와 동작 버튼(사이트 열기·복사·터미널·실행).
    명령은 앱이 대신 실행하지 않고 복사만 한다."""

    def __init__(self, guide, launcher=None, elevated: bool | None = None, parent=None):
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QCheckBox, QFrame, QScrollArea
        from ..core import guides as g
        super().__init__(parent)
        self.guide, self.launcher = guide, launcher
        self._g, self._QTimer, self._QUrl, self._QDS = g, QTimer, QUrl, QDesktopServices
        self.setWindowTitle(f"단계별 안내 · {guide.name}")
        h = min(620, 190 + 82 * max(1, len(guide.steps)))  # 단계 수에 맞춰 높이
        scr = (parent.screen() if parent is not None else QGuiApplication.primaryScreen())
        if scr is not None:
            h = min(h, scr.availableGeometry().height() - 80)  # 화면 밖으로 나가 닫기 버튼이 가려지지 않게
        self.resize(580, h)
        self.done_steps = g.load_done(guide.key)
        lay = QVBoxLayout(self)
        self.head = QLabel()
        lay.addWidget(self.head)
        if elevated:
            warn = QLabel("앱이 관리자 권한으로 실행 중이에요. 여기서 연 터미널도 관리자 권한이 되니, "
                          "Claude Code처럼 내 계정에 설치하는 도구는 시작 메뉴에서 일반 터미널을 열어 쓰는 게 좋아요.")
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#d97706;")
            lay.addWidget(warn)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        self.checks: list = []
        self.buttons: list = []
        for i, st in enumerate(guide.steps):
            card = QFrame()
            card.setObjectName("card")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            chk = QCheckBox()
            chk.setChecked(i in self.done_steps)
            chk.toggled.connect(lambda on, i=i: self._toggle(i, on))
            cl.addWidget(chk, 0, Qt.AlignTop)
            txt = f"<b>{i + 1}. {_esc(st.text)}</b>"
            if st.detail:
                txt += f"<br><span style='color:#8b93a1'>{_esc(st.detail)}</span>"
            if st.action and st.action["type"] == "copy":
                txt += f"<br><code style='background:rgba(127,127,127,0.15)'>&nbsp;{_esc(st.action['value'])}&nbsp;</code>"
            lbl = QLabel(txt)
            lbl.setWordWrap(True)
            lbl.setTextFormat(Qt.RichText)
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            cl.addWidget(lbl, 1)
            btn = None
            if st.action and not (st.action["type"] == "launch" and launcher is None):
                btn = QPushButton(st.action.get("label") or "열기")
                btn.setToolTip(self._tip(st.action))
                btn.clicked.connect(lambda _=False, a=st.action, i=i: self.run_action(i, a))
                cl.addWidget(btn, 0, Qt.AlignTop)
            self.checks.append(chk)
            self.buttons.append(btn)
            bl.addWidget(card)
        bl.addStretch(1)
        area.setWidget(body)
        lay.addWidget(area, 1)
        self.msg = QLabel("체크 표시는 기억돼요. 명령은 앱이 대신 실행하지 않고 복사만 해 드려요.")
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color: gray;")
        lay.addWidget(self.msg)
        bb = QDialogButtonBox()
        reset = bb.addButton("체크 모두 해제", QDialogButtonBox.ResetRole)
        reset.clicked.connect(lambda: [c.setChecked(False) for c in self.checks])
        bb.addButton("닫기", QDialogButtonBox.RejectRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._update_head()

    @staticmethod
    def _tip(a: dict) -> str:
        return {"url": f"브라우저로 열기: {a['value']}", "copy": f"클립보드에 복사: {a['value']}",
                "terminal": f"이 폴더에서 새 터미널 창 열기 (명령은 실행하지 않음): {a['value']}",
                "folder": f"탐색기로 열기: {a['value']}", "launch": "설치된 프로그램 실행"}.get(a["type"], "")

    def _toggle(self, i: int, on: bool) -> None:
        (self.done_steps.add if on else self.done_steps.discard)(i)
        try:
            self._g.save_done(self.guide.key, self.done_steps)
        except OSError:
            pass
        self._update_head()

    def _update_head(self) -> None:
        n, d = len(self.guide.steps), len(self.done_steps & set(range(len(self.guide.steps))))
        mark = "  <span style='color:#16a34a'>✔ 모두 끝</span>" if n and d == n else ""
        self.head.setText(f"<b>{_esc(self.guide.name)}</b> 단계별 안내 · {d} / {n}{mark}")

    def run_action(self, i: int, a: dict) -> str:
        t, v = a["type"], a.get("value", "")
        btn = self.buttons[i] if i < len(self.buttons) else None
        if t == "url" and v.startswith("https://"):
            self._QDS.openUrl(self._QUrl(v))
            msg = f"브라우저에서 열었어요: {v}"
        elif t == "copy":
            QGuiApplication.clipboard().setText(v)
            msg = f"복사했어요: {v}  (터미널이나 입력 칸에 Ctrl+V로 붙여 넣으세요)"
            if btn is not None:
                old = btn.text()
                btn.setText("복사됨 ✔")
                self._QTimer.singleShot(1500, lambda b=btn, o=old: b.setText(o))
        elif t == "folder":
            from pathlib import Path
            ok = Path(v).is_dir() and self._QDS.openUrl(self._QUrl.fromLocalFile(v))
            msg = f"폴더를 열었어요: {v}" if ok else f"폴더가 아직 없어요: {v}"
        elif t == "terminal":
            from pathlib import Path
            ok = self._g.open_terminal(Path(v))
            msg = (f"터미널을 열었어요: {v}" if ok else
                   f"터미널을 열지 못했어요. 시작 메뉴에서 'Terminal'을 열고 cd \"{v}\" 로 이동해 주세요.")
        elif t == "launch" and self.launcher:
            msg = self.launcher(self.guide.key) or ""
        else:
            msg = ""
        self.msg.setText(msg)
        return msg


def _esc(s: str) -> str:
    from html import escape
    return escape(str(s))


def _open_installed_apps() -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from .uninstall import INSTALLED_APPS_URI
    QDesktopServices.openUrl(QUrl(INSTALLED_APPS_URI))
