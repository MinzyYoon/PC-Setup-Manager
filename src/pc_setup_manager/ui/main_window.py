"""단일 설치 화면."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QSpinBox, QSplitter,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import config as cfg
from ..core import paths
from ..core.actions import STATUS_LABEL, Check, Plan, Status
from ..core.detection import Detection
from ..core.drives import list_drives, suggest_work_drive
from ..core.executor import Executor
from ..core.folder_manager import FolderTarget, build_folder_plan, preview_rows
from ..core.preset import ProgramChoice, SetupPreset, default_preset_name, load_preset, save_preset
from ..core.run_log import RunLogger
from .dialogs import CHECK_COLOR, ApprovalDialog, PlanDialog
from .theme import APPROVAL_LABEL, INSTALL_TYPE_COLOR, INSTALL_TYPE_LABEL, apply_theme
from .workers import DetectWorker, ExecWorker

COL_NAME, COL_TYPE, COL_VER, COL_STATUS, COL_PATH, COL_NOTE = range(6)
ROLE_KEY = Qt.UserRole + 1


class MainWindow(QMainWindow):
    def __init__(self, config_dir: Path | None = None, templates_dir: Path | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1280, 820)
        self.config_dir = config_dir or paths.resource_dir("configs")
        self.templates_dir = templates_dir or paths.resource_dir("templates")
        self.pool = QThreadPool.globalInstance()
        self.detections: dict[str, Detection] = {}
        self.version_combos: dict[str, QComboBox] = {}
        self.items_by_key: dict[str, QTreeWidgetItem] = {}
        self.plan: Plan | None = None
        self.running = False
        self.catalog = cfg.load_catalog(self.config_dir)
        self.modes = {m: cfg.load_mode(m, self.config_dir) for m in cfg.MODES}
        self._build_ui()
        self._load_drives()
        self._rebuild_programs()
        self.refresh_preview()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        v = QVBoxLayout(root)

        # 1) 기본 설정
        top = QGroupBox("기본 설정")
        th = QVBoxLayout(top)
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("모드"))
        self.rb_personal = QRadioButton("개인 PC")
        self.rb_company = QRadioButton("회사 PC")
        self.rb_personal.setChecked(True)
        self.mode_group = QButtonGroup(self)
        for rb in (self.rb_personal, self.rb_company):
            self.mode_group.addButton(rb)
            row1.addWidget(rb)
        self.mode_group.buttonToggled.connect(self._on_mode_changed)
        row1.addSpacing(24)
        row1.addWidget(QLabel("작업 드라이브"))
        self.cb_drive = QComboBox()
        self.cb_drive.setMinimumWidth(360)
        self.cb_drive.currentIndexChanged.connect(self.refresh_preview)
        row1.addWidget(self.cb_drive)
        btn_drv = QPushButton("새로고침")
        btn_drv.clicked.connect(self._load_drives)
        row1.addWidget(btn_drv)
        row1.addSpacing(24)
        row1.addWidget(QLabel("연도"))
        self.sp_year = QSpinBox()
        self.sp_year.setRange(2000, 2100)
        self.sp_year.setValue(datetime.now().year)
        self.sp_year.valueChanged.connect(self.refresh_preview)
        row1.addWidget(self.sp_year)
        row1.addStretch(1)
        self.chk_dark = QCheckBox("다크 모드")
        self.chk_dark.toggled.connect(lambda on: apply_theme(QApplication.instance(), on))
        row1.addWidget(self.chk_dark)
        th.addLayout(row1)

        row2 = QHBoxLayout()
        self.chk_test = QCheckBox("테스트 경로 사용")
        self.chk_test.setToolTip("실제 드라이브 대신 지정한 폴더 아래에 연도 폴더를 만듭니다.")
        self.chk_test.toggled.connect(self._on_test_toggled)
        row2.addWidget(self.chk_test)
        self.ed_test = QLineEdit(str(Path.home() / "PCSetupTest"))
        self.ed_test.editingFinished.connect(self.refresh_preview)
        row2.addWidget(self.ed_test, 1)
        btn_browse = QPushButton("찾아보기")
        btn_browse.clicked.connect(self._browse_test)
        row2.addWidget(btn_browse)
        row2.addSpacing(24)
        self.lbl_target = QLabel()
        self.lbl_target.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row2.addWidget(self.lbl_target, 2)
        th.addLayout(row2)
        v.addWidget(top)

        # 2) 폴더 미리보기 + 프로그램
        split = QSplitter(Qt.Horizontal)
        fbox = QGroupBox("생성할 폴더 (미리보기)")
        fl = QVBoxLayout(fbox)
        self.tree_folders = QTreeWidget()
        self.tree_folders.setHeaderLabels(["폴더 / 파일", "상태"])
        self.tree_folders.header().setSectionResizeMode(0, QHeaderView.Stretch)
        fl.addWidget(self.tree_folders)
        self.lbl_folder_sum = QLabel()
        fl.addWidget(self.lbl_folder_sum)
        split.addWidget(fbox)

        pbox = QGroupBox("설치할 프로그램")
        pl = QVBoxLayout(pbox)
        self.lbl_mode_hint = QLabel()
        self.lbl_mode_hint.setWordWrap(True)
        pl.addWidget(self.lbl_mode_hint)
        self.tree_prog = QTreeWidget()
        self.tree_prog.setHeaderLabels(["프로그램", "설치 방식", "버전", "현재 상태", "설치 경로", "참고"])
        self.tree_prog.setColumnWidth(COL_NAME, 230)
        self.tree_prog.setColumnWidth(COL_TYPE, 72)
        self.tree_prog.setColumnWidth(COL_VER, 210)
        self.tree_prog.setColumnWidth(COL_STATUS, 130)
        self.tree_prog.setColumnWidth(COL_PATH, 140)
        self.tree_prog.itemChanged.connect(self._on_prog_item_changed)
        pl.addWidget(self.tree_prog)
        prow = QHBoxLayout()
        self.btn_detect = QPushButton("설치 상태 검사")
        self.btn_detect.clicked.connect(self.start_detection)
        self.btn_defaults = QPushButton("기본 선택으로")
        self.btn_defaults.clicked.connect(lambda: self._apply_selection_defaults())
        self.btn_save_defaults = QPushButton("현재 선택을 개인 기본값으로 저장")
        self.btn_save_defaults.clicked.connect(self._save_personal_defaults)
        self.btn_approval = QPushButton("회사 승인 상태 편집")
        self.btn_approval.clicked.connect(self._edit_approvals)
        for b in (self.btn_detect, self.btn_defaults, self.btn_save_defaults, self.btn_approval):
            prow.addWidget(b)
        prow.addStretch(1)
        self.lbl_prog_sum = QLabel()
        prow.addWidget(self.lbl_prog_sum)
        pl.addLayout(prow)
        split.addWidget(pbox)
        split.setSizes([380, 900])
        v.addWidget(split, 1)

        # 3) 실행
        brow = QHBoxLayout()
        b_save = QPushButton("구성 저장")
        b_save.clicked.connect(self._save_preset)
        b_load = QPushButton("구성 불러오기")
        b_load.clicked.connect(self._load_preset)
        b_logs = QPushButton("로그 폴더 열기")
        b_logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.app_log_dir()))))
        for b in (b_save, b_load, b_logs):
            brow.addWidget(b)
        brow.addStretch(1)
        self.btn_preview = QPushButton("실행 계획 보기")
        self.btn_preview.clicked.connect(lambda: self._show_plan(confirm=False))
        self.btn_run = QPushButton("폴더 생성 실행")
        self.btn_run.setDefault(True)
        self.btn_run.setStyleSheet("font-weight: bold; padding: 6px 18px;")
        self.btn_run.clicked.connect(lambda: self._show_plan(confirm=True))
        brow.addWidget(self.btn_preview)
        brow.addWidget(self.btn_run)
        v.addLayout(brow)

        prow2 = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setValue(0)
        prow2.addWidget(self.progress, 2)
        self.lbl_result = QLabel("대기 중")
        prow2.addWidget(self.lbl_result, 3)
        v.addLayout(prow2)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(150)
        v.addWidget(self.log)
        self.setCentralWidget(root)

    # ------------------------------------------------------------ helpers
    @property
    def mode(self) -> str:
        return "company" if self.rb_company.isChecked() else "personal"

    def append_log(self, msg: str) -> None:
        self.log.appendPlainText(f"[{datetime.now():%H:%M:%S}] {msg}")

    def _load_drives(self) -> None:
        current = self.cb_drive.currentData()
        self.cb_drive.blockSignals(True)
        self.cb_drive.clear()
        drives = list_drives()
        for d in drives:
            self.cb_drive.addItem(d.display(), d.root)
        if not drives:
            self.cb_drive.addItem("감지된 드라이브 없음 (Windows가 아니거나 접근 불가)", None)
            self.chk_test.setChecked(True)
        else:
            idx = self.cb_drive.findData(current)
            if idx < 0:
                s = suggest_work_drive(drives)
                idx = self.cb_drive.findData(s.root) if s else 0
            self.cb_drive.setCurrentIndex(max(idx, 0))
        self.cb_drive.blockSignals(False)
        self.append_log(f"드라이브 {len(drives)}개 감지")
        self.refresh_preview()

    def _on_test_toggled(self, on: bool) -> None:
        self.ed_test.setEnabled(on)
        self.cb_drive.setEnabled(not on)
        self.refresh_preview()

    def _browse_test(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "테스트 경로 선택", self.ed_test.text())
        if d:
            self.ed_test.setText(d)
            self.chk_test.setChecked(True)
            self.refresh_preview()

    def target(self) -> FolderTarget | None:
        if self.chk_test.isChecked():
            t = self.ed_test.text().strip()
            return FolderTarget(Path(t), self.sp_year.value()) if t else None
        root = self.cb_drive.currentData()
        return FolderTarget(Path(root), self.sp_year.value()) if root else None

    # ------------------------------------------------------------ folders
    def refresh_preview(self) -> None:
        if not hasattr(self, "tree_folders"):
            return
        t = self.target()
        self.tree_folders.clear()
        if t is None:
            self.plan = None
            self.lbl_target.setText("대상 경로를 선택하세요")
            self.lbl_folder_sum.setText("")
            return
        tag = " [테스트 경로]" if self.chk_test.isChecked() else ""
        self.lbl_target.setText(f"대상: <b>{t.year_root}</b>{tag}")
        self.plan = build_folder_plan(self.modes[self.mode], t, self.templates_dir)
        nodes: dict[str, QTreeWidgetItem] = {}
        for rel, kind, state in preview_rows(self.plan, t.year_root):
            label = {Check.TODO: "새로 생성", Check.DONE: "이미 있음", Check.CONFLICT: "충돌"}[state]
            if rel == ".":
                node = QTreeWidgetItem([str(t.year_root), label])
                self.tree_folders.addTopLevelItem(node)
                nodes["."] = node
            else:
                parent_rel = rel.rsplit("/", 1)[0] if "/" in rel else "."
                parent = nodes.get(parent_rel, nodes.get("."))
                name = rel.rsplit("/", 1)[-1] + ("" if kind == "folder" else "  (파일)")
                node = QTreeWidgetItem(parent, [name, label])
                nodes[rel] = node
            node.setForeground(1, QBrush(QColor(CHECK_COLOR[state])))
        self.tree_folders.expandAll()
        self.lbl_folder_sum.setText(f"새로 생성 {self.plan.count(Check.TODO)} · 이미 있음 {self.plan.count(Check.DONE)}"
                                    f" · 충돌 {self.plan.count(Check.CONFLICT)}")

    # ----------------------------------------------------------- programs
    def _on_mode_changed(self, *_):
        if not self.rb_personal.isChecked() and not self.rb_company.isChecked():
            return
        self._rebuild_programs()
        self.refresh_preview()

    def _rebuild_programs(self, choices: dict[str, ProgramChoice] | None = None) -> None:
        mode = self.mode
        self.tree_prog.blockSignals(True)
        self.tree_prog.clear()
        self.version_combos.clear()
        self.items_by_key.clear()
        for cat in self.catalog.categories:
            progs = [p for p in self.catalog.in_category(cat.key) if p.visible_in(mode)]
            if not progs:
                continue
            top = QTreeWidgetItem([cat.name])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            top.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            self.tree_prog.addTopLevelItem(top)
            for p in progs:
                it = QTreeWidgetItem(top)
                it.setData(0, ROLE_KEY, p.key)
                name = p.name + ("  ★필수" if p.required else "")
                it.setText(COL_NAME, name)
                it.setText(COL_TYPE, INSTALL_TYPE_LABEL[p.install_type])
                it.setForeground(COL_TYPE, QBrush(QColor(INSTALL_TYPE_COLOR[p.install_type])))
                it.setToolTip(COL_TYPE, self.catalog.install_types.get(p.install_type, ""))
                selectable = p.selectable_in(mode)
                # 선택 불가 항목도 체크박스는 보이되 비활성화
                flags = Qt.ItemIsEnabled | Qt.ItemIsUserCheckable if selectable else Qt.ItemIsUserCheckable
                it.setFlags(flags)
                checked = p.default_selected.get(mode, False) and selectable
                if choices is not None:
                    c = choices.get(p.key)
                    checked = bool(c and c.selected and selectable)
                it.setCheckState(COL_NAME, Qt.Checked if checked else Qt.Unchecked)
                it.setText(COL_NOTE, self._note_for(p, mode))
                it.setToolTip(COL_NOTE, self._tooltip_for(p, mode))
                self.items_by_key[p.key] = it
                if p.versions:
                    cb = QComboBox()
                    for opt in p.versions:
                        cb.addItem(opt.label, opt.key)
                    want = (choices.get(p.key).version if choices and choices.get(p.key) else None) or p.default_version
                    idx = cb.findData(want)
                    cb.setCurrentIndex(max(idx, 0))
                    cb.setEnabled(selectable)
                    if p.version_note:
                        cb.setToolTip(p.version_note)
                    self.tree_prog.setItemWidget(it, COL_VER, cb)
                    self.version_combos[p.key] = cb
                self._show_detection(p.key)
            top.setExpanded(True)
        self.tree_prog.blockSignals(False)
        self.btn_save_defaults.setVisible(mode == "personal")
        self.btn_approval.setVisible(mode == "company")
        if mode == "company":
            n_ok = sum(1 for p in self.catalog.programs if p.company_candidate and p.company_approval == "APPROVED")
            self.lbl_mode_hint.setText(
                "회사 모드: 기본으로 선택된 프로그램이 없습니다. 사내 정책과 라이선스를 확인해 '승인됨'으로 바꾼 "
                f"프로그램만 직접 선택할 수 있습니다. (현재 승인 {n_ok}개) Career, Personal 폴더는 만들지 않습니다.")
        else:
            self.lbl_mode_hint.setText("개인 모드: ★필수와 기본 체크 항목이 선택되어 있습니다. "
                                       "선택을 바꾼 뒤 '현재 선택을 개인 기본값으로 저장'하면 다음 실행부터 적용됩니다.")
        self._update_prog_summary()

    def _note_for(self, p: cfg.Program, mode: str) -> str:
        parts = []
        if mode == "company":
            parts.append(APPROVAL_LABEL[p.company_approval])
        if p.requires_admin:
            parts.append("관리자")
        if p.license_login.get("required"):
            parts.append("로그인/라이선스")
        if p.installer.get("method") == "vscode_extension":
            parts.append("VS Code 확장")
        return " · ".join(parts)

    def _tooltip_for(self, p: cfg.Program, mode: str) -> str:
        lines = []
        if mode == "company" and p.company_note:
            lines.append("회사 확인: " + p.company_note)
        if p.license_login.get("note"):
            lines.append("라이선스/로그인: " + p.license_login["note"])
        if p.post_install:
            lines.append("설치 후: " + " / ".join(p.post_install))
        if p.official_url:
            lines.append("공식: " + p.official_url)
        return "\n".join(lines)

    def _on_prog_item_changed(self, *_):
        self._update_prog_summary()

    def selected_programs(self) -> list[tuple[cfg.Program, str | None]]:
        out = []
        for key, it in self.items_by_key.items():
            if it.checkState(COL_NAME) == Qt.Checked:
                cb = self.version_combos.get(key)
                out.append((self.catalog.by_key(key), cb.currentData() if cb else None))
        return out

    def _update_prog_summary(self) -> None:
        sel = self.selected_programs()
        c = Counter(p.install_type for p, _ in sel)
        self.lbl_prog_sum.setText(f"선택 {len(sel)}개 (자동 {c['AUTO']} · 부분 자동 {c['SEMI_AUTO']} · 수동 {c['MANUAL']})")

    def _apply_selection_defaults(self) -> None:
        self._rebuild_programs()

    def _save_personal_defaults(self) -> None:
        keys = [p.key for p, _ in self.selected_programs()]
        path = cfg.save_user_overrides(personal_default_selected=keys)
        for p in self.catalog.programs:
            p.default_selected["personal"] = p.key in keys
        self.append_log(f"개인 기본 선택 {len(keys)}개 저장: {path}")
        QMessageBox.information(self, "저장됨", f"개인 PC 기본 선택 {len(keys)}개를 저장했습니다.\n{path}")

    def _edit_approvals(self) -> None:
        dlg = ApprovalDialog(self.catalog.programs, self)
        if dlg.exec():
            vals = dlg.values()
            path = cfg.save_user_overrides(company_approval=vals)
            for p in self.catalog.programs:
                if p.key in vals:
                    p.company_approval = vals[p.key]
            self.append_log(f"회사 승인 상태 저장: {path}")
            self._rebuild_programs()

    # ---------------------------------------------------------- detection
    def start_detection(self) -> None:
        progs = [p for p in self.catalog.programs if p.visible_in(self.mode)]
        self.btn_detect.setEnabled(False)
        self.append_log(f"설치 상태 검사 시작 ({len(progs)}개)")
        w = DetectWorker(progs)
        w.signals.one.connect(self._on_detected)
        w.signals.done.connect(self._on_detect_done)
        self.pool.start(w)

    def _on_detected(self, key: str, d: Detection) -> None:
        self.detections[key] = d
        self._show_detection(key)

    def _on_detect_done(self) -> None:
        self.btn_detect.setEnabled(True)
        n = sum(1 for d in self.detections.values() if d.installed)
        self.append_log(f"설치 상태 검사 완료: 설치됨 {n}개")

    def _show_detection(self, key: str) -> None:
        it = self.items_by_key.get(key)
        if it is None:
            return
        d = self.detections.get(key)
        if d is None:
            it.setText(COL_STATUS, "검사 전")
            return
        if d.installed:
            it.setText(COL_STATUS, f"설치됨 {d.version}".strip())
            it.setForeground(COL_STATUS, QBrush(QColor("#2e9d5b")))
        elif d.installed is False:
            it.setText(COL_STATUS, "미설치")
            it.setForeground(COL_STATUS, QBrush(QColor("#d08a1c")))
        else:
            it.setText(COL_STATUS, "확인 불가")
        it.setToolTip(COL_STATUS, d.message)
        it.setText(COL_PATH, d.path)
        it.setToolTip(COL_PATH, d.path)

    # -------------------------------------------------------------- preset
    def current_preset(self) -> SetupPreset:
        progs = {}
        for key, it in self.items_by_key.items():
            cb = self.version_combos.get(key)
            progs[key] = ProgramChoice(it.checkState(COL_NAME) == Qt.Checked, cb.currentData() if cb else None)
        return SetupPreset(mode=self.mode, drive=self.cb_drive.currentData(), year=self.sp_year.value(),
                           test_root=self.ed_test.text() if self.chk_test.isChecked() else None, programs=progs)

    def _preset_dir(self) -> Path:
        t = self.target()
        if t and (t.year_root / "00_PC_Setup" / "Configs").is_dir():
            return t.year_root / "00_PC_Setup" / "Configs"
        d = paths.user_data_dir() / "Presets"
        d.mkdir(exist_ok=True)
        return d

    def _save_preset(self) -> None:
        start = str(self._preset_dir() / default_preset_name(self.mode))
        fn, _ = QFileDialog.getSaveFileName(self, "설치 구성 저장", start, "JSON (*.json)",
                                            options=QFileDialog.DontConfirmOverwrite)
        if not fn:
            return
        try:
            path = save_preset(self.current_preset(), Path(fn))
        except FileExistsError:
            QMessageBox.warning(self, "저장 안 함", "같은 이름의 파일이 이미 있습니다. 기존 파일을 덮어쓰지 않으니 다른 이름을 지정하세요.")
            return
        self.append_log(f"설치 구성 저장: {path}")

    def _load_preset(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(self, "설치 구성 불러오기", str(self._preset_dir()), "JSON (*.json)")
        if fn:
            try:
                self.apply_preset(load_preset(Path(fn)))
            except (cfg.ConfigError, OSError) as e:
                QMessageBox.critical(self, "불러오기 실패", str(e))
                return
            self.append_log(f"설치 구성 불러옴: {fn}")

    def apply_preset(self, preset: SetupPreset) -> None:
        self.mode_group.blockSignals(True)
        (self.rb_company if preset.mode == "company" else self.rb_personal).setChecked(True)
        self.mode_group.blockSignals(False)
        self.sp_year.blockSignals(True)
        self.sp_year.setValue(preset.year)
        self.sp_year.blockSignals(False)
        if preset.test_root:
            self.ed_test.setText(preset.test_root)
            self.chk_test.setChecked(True)
        elif preset.drive:
            idx = self.cb_drive.findData(preset.drive)
            if idx >= 0:
                self.chk_test.setChecked(False)
                self.cb_drive.setCurrentIndex(idx)
            else:
                self.append_log(f"구성의 드라이브 {preset.drive}가 이 PC에 없어 현재 선택을 유지합니다")
        self._rebuild_programs(preset.programs)
        self.refresh_preview()

    # ----------------------------------------------------------------- run
    def _show_plan(self, confirm: bool) -> None:
        if self.running:
            return
        self.refresh_preview()
        if self.plan is None:
            QMessageBox.warning(self, "대상 없음", "작업 드라이브 또는 테스트 경로를 선택하세요.")
            return
        dlg = PlanDialog(self.plan, self.selected_programs(), self.mode, confirm, self)
        if confirm and dlg.exec():
            self.run_plan()
        elif not confirm:
            dlg.exec()

    def run_plan(self) -> None:
        plan = self.plan
        if plan is None:
            return
        t = self.target()
        self.running = True
        self.btn_run.setEnabled(False)
        self.logger = RunLogger("folders")
        self.logger.info(f"{APP_NAME} {__version__} 폴더 생성 시작: {t.year_root} 모드={self.mode}"
                         + (" (테스트 경로)" if self.chk_test.isChecked() else ""))
        self.progress.setMaximum(len(plan.items))
        self.progress.setValue(0)
        w = ExecWorker(plan, Executor(self.logger))
        w.signals.progress.connect(self._on_exec_progress)
        w.signals.done.connect(self._on_exec_done)
        self.pool.start(w)

    def _on_exec_progress(self, i: int, total: int, item) -> None:
        self.progress.setValue(i)
        r = item.result
        if r and r.status in (Status.SUCCESS, Status.FAILED):
            self.append_log(f"{STATUS_LABEL[r.status]}: {item.action.describe()} {r.message}")

    def _on_exec_done(self, summary: Counter) -> None:
        self.running = False
        self.btn_run.setEnabled(True)
        text = (f"완료 — 성공 {summary[Status.SUCCESS]} · 건너뜀(이미 있음) {summary[Status.ALREADY_EXISTS]}"
                f" · 실패 {summary[Status.FAILED]}")
        self.lbl_result.setText(text)
        self.logger.info(text)
        t = self.target()
        copied = self.logger.copy_to(t.year_root / "00_PC_Setup" / "Logs") if t else None
        self.append_log(text)
        self.append_log(f"로그: {copied or self.logger.text_path}")
        self.refresh_preview()
