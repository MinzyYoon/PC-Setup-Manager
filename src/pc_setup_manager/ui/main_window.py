"""단일 설치 화면."""
from __future__ import annotations

import os
import time

from collections import Counter
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, QThreadPool
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QSpinBox, QSplitter,
                               QTabWidget, QToolButton, QMenu, QFrame, QInputDialog, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import ai_context
from ..core import winget as winget_mod
from ..core import config as cfg
from ..core import catalog_store as store
from ..core import layouts
from ..core import settings as app_settings
from ..core.self_archive import build_archive_plan
from ..core import paths
from ..core.actions import STATUS_LABEL, Check, Plan, Status
from ..core.detection import Detection
from ..core.drives import list_drives, suggest_work_drive
from ..core.executor import Executor
from ..core.folder_manager import FolderTarget, build_folder_plan, check_root_name, preview_rows
from ..core.installer import EnvInfo, InstallContext, append_install_report, build_install_plan
from ..core import folder_presets, role_presets
from ..core.preset import ProgramChoice, SetupPreset, default_preset_name, load_preset, save_preset
from ..core.run_log import RunLogger
from .program_manager import ProgramManagerDialog
from .folder_editor import FolderLayoutDialog
from .uninstall import open_installed_apps
from .dialogs import (CHECK_COLOR, RESULT_COLOR, RESULT_LABEL, ApprovalDialog, InstallDialog, PlanDialog,
                      SelectionDialog, result_row)
from .theme import APPROVAL_LABEL, INSTALL_TYPE_COLOR, INSTALL_TYPE_LABEL, apply_theme
from .widgets import StatCard
from .workers import DetectWorker, EnvWorker, ExecWorker

COL_NAME, COL_REQ, COL_TYPE, COL_VER, COL_STATUS, COL_PATH, COL_NOTE = range(7)
ROLE_KEY = Qt.UserRole + 1


def _is_under(p: Path, parent: Path) -> bool:
    try:
        Path(p).resolve().relative_to(Path(parent).resolve())
        return True
    except (ValueError, OSError):
        return False


class MainWindow(QMainWindow):
    def __init__(self, config_dir: Path | None = None, templates_dir: Path | None = None):  # noqa: D401
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1280, 820)
        self.config_dir = config_dir or paths.resource_dir("configs")
        self.templates_dir = templates_dir or paths.resource_dir("templates")
        self.pool = QThreadPool.globalInstance()
        from .workers import ProgressBridge
        self._progress_bridge = ProgressBridge()
        self._progress_bridge.progress.connect(
            lambda pct: self._progress_dlg.set_progress(pct) if getattr(self, "_progress_dlg", None) else None)
        self.detections: dict[str, Detection] = {}
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._on_tick)
        self.version_combos: dict[str, QComboBox] = {}
        self.items_by_key: dict[str, QTreeWidgetItem] = {}
        self.plan: Plan | None = None
        self.env: EnvInfo | None = None
        self.executor: Executor | None = None
        self.running = False
        self.catalog_data = store.load_active_dict()
        self.catalog = cfg.parse_catalog(self.catalog_data)
        self.modes = layouts.load_active()
        self._build_ui()
        self._load_drives()
        self._rebuild_programs()
        self.refresh_preview()
        self._start_env_probe()
        self.start_detection()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        """화면: PC 종류(공통) → 상태 카드 → [프로그램 탭: 프로그램 프리셋] / [폴더 탭: 생성 위치·최상위 폴더·폴더 구조] → 실행."""
        root = QWidget()
        v = QVBoxLayout(root)
        v.setSpacing(10)

        # 1) 세 가지 선택 (한 줄)
        top = QHBoxLayout()
        top.addWidget(QLabel("<b>PC 종류</b>"))
        self.rb_personal = QRadioButton("개인 PC")
        self.rb_company = QRadioButton("회사 PC")
        self.rb_personal.setChecked(True)
        self.mode_group = QButtonGroup(self)
        for rb in (self.rb_personal, self.rb_company):
            self.mode_group.addButton(rb)
            top.addWidget(rb)
        self.mode_group.buttonToggled.connect(self._on_mode_changed)
        mode_hint = QLabel("회사 PC는 승인된 프로그램만 고를 수 있고, 개인 폴더(Career·Personal·Library)는 만들지 않아요")
        mode_hint.setStyleSheet("color: gray;")
        top.addSpacing(16)
        top.addWidget(mode_hint)
        top.addStretch(1)
        self._top_row = top  # 오른쪽 끝에 '새 버전'·'더보기' 버튼이 붙는다
        v.addLayout(top)

        # 프로그램 탭에 들어갈 '프로그램 프리셋' 줄
        rrow = QHBoxLayout()
        rrow.addWidget(QLabel("<b>프로그램 프리셋</b>"))
        self.cb_role = QComboBox()
        self.cb_role.setMinimumWidth(190)
        self.cb_role.setToolTip("고르면 필수 프로그램 + 역할에 맞는 프로그램을 체크합니다. 체크는 직접 다시 바꿀 수 있습니다.")
        self.cb_role.activated.connect(self._on_role_selected)
        rrow.addWidget(self.cb_role)
        self.btn_role_menu = QToolButton()
        self.btn_role_menu.setText("⋯")
        self.btn_role_menu.setToolTip("내 프리셋 저장/삭제, 파일로 내보내기/가져오기")
        self.btn_role_menu.setPopupMode(QToolButton.InstantPopup)
        rm = QMenu(self.btn_role_menu)
        rm.addAction("현재 선택을 내 프리셋으로 저장…", self._save_role_preset)
        rm.addAction("선택한 내 프리셋 삭제", self._delete_role_preset)
        rm.addSeparator()
        rm.addAction("프리셋 내보내기 (파일로 저장)…", self._save_preset)
        rm.addAction("프리셋 가져오기 (파일에서)…", self._load_preset)
        self.btn_role_menu.setMenu(rm)
        rrow.addWidget(self.btn_role_menu)
        self.lbl_role = QLabel()
        self.lbl_role.setStyleSheet("color: gray;")
        self.lbl_role.setWordWrap(True)
        rrow.addWidget(self.lbl_role, 1)

        # 폴더 탭에 들어갈 '생성 위치' 줄 (폴더 구조를 만들 드라이브)
        lrow = QHBoxLayout()
        lrow.addWidget(QLabel("<b>생성 위치</b>"))
        self.cb_drive = QComboBox()
        self.cb_drive.setMinimumWidth(260)
        self.cb_drive.currentIndexChanged.connect(self.refresh_preview)
        lrow.addWidget(self.cb_drive)
        btn_drv = QToolButton()
        btn_drv.setText("↻")
        btn_drv.setToolTip("드라이브 목록 새로고침")
        btn_drv.clicked.connect(self._load_drives)
        lrow.addWidget(btn_drv)
        self.sp_year = QSpinBox(root)  # 문서 템플릿의 {year} 값 (화면에는 표시하지 않음)
        self.sp_year.setVisible(False)
        self.sp_year.setRange(2000, 2100)
        self.sp_year.setValue(datetime.now().year)
        self.sp_year.setSuffix(" 년")
        self.sp_year.valueChanged.connect(self.refresh_preview)
        st = app_settings.load()
        self.ed_root = QLineEdit(str(st.get("root_name", datetime.now().year)))
        self.ed_root.setPlaceholderText("비우면 드라이브 바로 아래")
        self.ed_root.setToolTip("폴더 구조를 만들 최상위 폴더 이름. 예: 2026, Workspace, Work")
        self.ed_root.setMaximumWidth(220)
        self.ed_root.editingFinished.connect(self._on_root_name)
        lrow.addSpacing(16)
        trow = lrow
        self.lbl_target = QLabel()
        self.lbl_target.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_target.setStyleSheet("color: gray;")
        self.chk_test = QCheckBox("테스트 폴더에 만들기")
        self.chk_test.setToolTip("실제 드라이브 대신 지정한 폴더 아래에 연도 폴더를 만듭니다. 처음엔 이걸로 확인해 보세요.")
        self.chk_test.toggled.connect(self._on_test_toggled)
        trow.addWidget(self.chk_test)
        self.ed_test = QLineEdit(str(Path.home() / "PCSetupTest"))
        self.ed_test.editingFinished.connect(self.refresh_preview)
        trow.addWidget(self.ed_test, 1)
        self.btn_browse = QPushButton("찾아보기")
        self.btn_browse.clicked.connect(self._browse_test)
        trow.addWidget(self.btn_browse)
        trow.addStretch(1)

        # 상태 카드
        crow = QHBoxLayout()
        crow.setSpacing(12)
        self.card_pc = StatCard("이 PC에 설치됨")
        self.card_todo = StatCard("이번에 새로 설치")
        self.card_folder = StatCard("새로 만들 폴더")
        self.card_run = StatCard("진행 상태")
        self.card_todo.set_clickable(True, "클릭하면 선택한 프로그램 목록을 한눈에 볼 수 있어요")
        self.card_todo.clicked.connect(self.show_selection)
        self.card_run.set_clickable(True, "클릭하면 설치 창(진행 상황 / 지난 설치 결과)을 다시 열어요")
        self.card_run.clicked.connect(self._show_progress_dialog)
        for c in (self.card_pc, self.card_todo, self.card_folder, self.card_run):
            crow.addWidget(c, 1)
        v.addLayout(crow)
        self._run_counts: Counter = Counter()
        self._run_text = ("대기 중", "설치 시작을 누르면 여기서 진행 상황을 볼 수 있어요")

        # 2) 프로그램 / 폴더 탭
        self.tabs = QTabWidget()
        ptab = QWidget()
        pl = QVBoxLayout(ptab)
        pl.addLayout(rrow)
        # 프로그램 설치 위치 (비우면 각 프로그램 기본 위치)
        irow = QHBoxLayout()
        irow.addWidget(QLabel("<b>설치 위치</b>"))
        self.ed_install_root = QLineEdit(str(app_settings.load().get("install_root", "") or ""))
        self.ed_install_root.setPlaceholderText("비우면 기본 위치 (보통 C:\\Program Files)")
        self.ed_install_root.setToolTip("예: D:\\Programs → D:\\Programs\\Blender 처럼 프로그램별 폴더에 설치합니다.\n"
                                        "설치 파일이 경로 지정을 지원하는 프로그램만 따르고, 나머지는 기본 위치에 설치됩니다.")
        self.ed_install_root.setMinimumWidth(300)
        self.ed_install_root.editingFinished.connect(self._on_install_root)
        irow.addWidget(self.ed_install_root)
        btn_iroot = QPushButton("찾아보기…")
        btn_iroot.clicked.connect(self._browse_install_root)
        irow.addWidget(btn_iroot)
        self.lbl_install_root = QLabel("지원하는 프로그램만 이 위치를 따릅니다")
        self.lbl_install_root.setStyleSheet("color: gray;")
        irow.addWidget(self.lbl_install_root, 1)
        pl.addLayout(irow)
        self.lbl_mode_hint = QLabel()
        self.lbl_mode_hint.setWordWrap(True)
        self.lbl_mode_hint.setStyleSheet("color: gray;")
        pl.addWidget(self.lbl_mode_hint)
        self.tree_prog = QTreeWidget()
        self.tree_prog.setHeaderLabels(["프로그램", "필수", "설치 방식", "버전", "현재 상태", "설치 경로", "설명"])
        self.tree_prog.setColumnWidth(COL_NAME, 280)
        self.tree_prog.setColumnWidth(COL_REQ, 44)
        self.tree_prog.setColumnWidth(COL_TYPE, 80)
        self.tree_prog.setColumnWidth(COL_VER, 230)
        self.tree_prog.setColumnWidth(COL_STATUS, 240)
        self.tree_prog.setColumnHidden(COL_PATH, True)   # 상태 칸 툴팁에 경로 표시
        self.tree_prog.setColumnHidden(COL_NOTE, True)   # 설명은 아래 정보 카드에 표시
        self.tree_prog.itemChanged.connect(self._on_prog_item_changed)
        self.tree_prog.currentItemChanged.connect(lambda cur, _prev: self._show_info(cur))
        self.tree_prog.itemDoubleClicked.connect(self._on_prog_double_click)
        self.tree_prog.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree_prog.customContextMenuRequested.connect(self._prog_context_menu)
        pl.addWidget(self.tree_prog, 1)

        # 선택한 프로그램 정보 (설명, 라이선스, 공식 사이트)
        self.info = QFrame()
        self.info.setObjectName("card")
        il = QHBoxLayout(self.info)
        il.setContentsMargins(14, 10, 14, 10)
        self.lbl_info = QLabel("프로그램을 클릭하면 어떤 프로그램인지, 라이선스·로그인이 필요한지 여기에 보여요.")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setTextFormat(Qt.RichText)
        il.addWidget(self.lbl_info, 1)
        self.btn_launch = QPushButton("▶  실행")
        self.btn_launch.setObjectName("launch")
        self.btn_launch.setVisible(False)
        self.btn_launch.setToolTip("설치된 프로그램을 실행합니다")
        self.btn_launch.clicked.connect(self._launch_selected)
        il.addWidget(self.btn_launch)
        self.btn_guide = QPushButton("단계별 안내")
        self.btn_guide.setVisible(False)
        self.btn_guide.setToolTip("설치하고 쓰기까지 해야 할 일(로그인, 설정, 직접 설치 방법)을 단계별로 보여줘요")
        self.btn_guide.clicked.connect(lambda: getattr(self, "_info_key", None) and self.show_guide(self._info_key))
        il.addWidget(self.btn_guide)
        self.btn_site = QPushButton("공식 사이트 열기")
        self.btn_site.setEnabled(False)
        self.btn_site.clicked.connect(self._open_site)
        il.addWidget(self.btn_site)
        pl.addWidget(self.info)
        self._info_url = ""
        prow = QHBoxLayout()
        self.btn_detect = QPushButton("설치 상태 검사")
        self.btn_detect.clicked.connect(self.start_detection)
        prow.addWidget(self.btn_detect)
        self.btn_manage = QPushButton("프로그램 목록 관리 ▾")
        self.btn_manage.setToolTip("설치 목록 자체를 편집합니다 (추가, 수정, 목록에서 삭제, 기본값, 회사 승인)")
        m = QMenu(self.btn_manage)
        self.btn_defaults = m.addAction("기본 선택으로 되돌리기", self._apply_selection_defaults)
        self.btn_save_defaults = m.addAction("현재 선택을 개인 기본값으로 저장", self._save_personal_defaults)
        self.btn_approval = m.addAction("회사 승인 상태 편집…", self._edit_approvals)
        m.addSeparator()
        m.addAction("프로그램 추가·수정·삭제…", self._open_manager)
        self.btn_manage.setMenu(m)
        prow.addWidget(self.btn_manage)
        prow.addSpacing(12)
        prow.addWidget(QLabel("보기"))
        self.cb_filter = QComboBox()
        for lab, key in (("전체", "all"), ("선택한 것만", "selected"), ("미설치만", "missing"), ("설치됨만", "installed"), ("업데이트 있음", "update")):
            self.cb_filter.addItem(lab, key)
        self.cb_filter.currentIndexChanged.connect(self._apply_filter)
        prow.addWidget(self.cb_filter)
        self.btn_all = QPushButton("전체 선택")
        self.btn_all.setToolTip("지금 목록에 보이는 프로그램을 모두 체크합니다 (보기 필터 기준, 회사 PC는 승인된 것만)")
        self.btn_all.clicked.connect(lambda: self.set_all_checked(True))
        prow.addWidget(self.btn_all)
        self.btn_none = QPushButton("전체 해제")
        self.btn_none.setToolTip("지금 목록에 보이는 프로그램의 체크를 모두 뺍니다")
        self.btn_none.clicked.connect(lambda: self.set_all_checked(False))
        prow.addWidget(self.btn_none)
        prow.addStretch(1)
        self.lbl_prog_sum = QLabel()
        prow.addWidget(self.lbl_prog_sum)
        self.btn_sel = QPushButton("선택 목록 보기")
        self.btn_sel.setToolTip("체크한 프로그램을 새로 설치 / 이미 설치됨 / 직접 설치로 나눠 보여줍니다")
        self.btn_sel.clicked.connect(self.show_selection)
        prow.addWidget(self.btn_sel)
        pl.addLayout(prow)
        self.tabs.addTab(ptab, "프로그램")

        ftab = QWidget()
        fl = QVBoxLayout(ftab)
        fl.addLayout(lrow)
        yrow = QHBoxLayout()
        yrow.addWidget(QLabel("<b>최상위 폴더</b>"))
        yrow.addWidget(self.ed_root)
        yrow.addSpacing(20)
        yrow.addWidget(QLabel("<b>폴더 구조</b>"))
        self.cb_fpreset = QComboBox()
        self.cb_fpreset.setMinimumWidth(180)
        self.cb_fpreset.activated.connect(self._on_folder_preset)
        yrow.addWidget(self.cb_fpreset)
        self.btn_fp_menu = QToolButton()
        self.btn_fp_menu.setText("⋯")
        self.btn_fp_menu.setToolTip("내 폴더 구조 프리셋 저장/삭제")
        self.btn_fp_menu.setPopupMode(QToolButton.InstantPopup)
        fm = QMenu(self.btn_fp_menu)
        fm.addAction("현재 구조를 내 프리셋으로 저장…", self._save_folder_preset)
        fm.addAction("선택한 내 프리셋 삭제", self._delete_folder_preset)
        self.btn_fp_menu.setMenu(fm)
        yrow.addWidget(self.btn_fp_menu)
        self.lbl_fpreset = QLabel()
        self.lbl_fpreset.setStyleSheet("color: gray;")
        self.lbl_fpreset.setWordWrap(True)
        yrow.addWidget(self.lbl_fpreset, 1)
        fl.addLayout(yrow)
        fl.addWidget(self.lbl_target)
        self.tree_folders = QTreeWidget()
        self.tree_folders.setHeaderLabels(["폴더 / 파일", "상태"])
        self.tree_folders.header().setSectionResizeMode(0, QHeaderView.Stretch)
        fl.addWidget(self.tree_folders)
        self.lbl_library = QLabel()
        self.lbl_library.setWordWrap(True)
        self.lbl_library.setStyleSheet("color: gray;")
        fl.addWidget(self.lbl_library)
        frow = QHBoxLayout()
        b_layout = QPushButton("폴더 구조 편집…")
        b_layout.setToolTip("개인/회사 폴더 구조 편집, 프리셋, 기본 구조 복원 (디스크의 기존 폴더는 건드리지 않음)")
        b_layout.clicked.connect(self._open_layout_editor)
        self.btn_library = QPushButton("Library 경로…")
        self.btn_library.setToolTip("이미 있는 누적 Library 폴더를 지정하면 새로 만들지 않고 재사용합니다.")
        self.btn_library.clicked.connect(self._choose_library)
        frow.addWidget(b_layout)
        frow.addWidget(self.btn_library)
        frow.addStretch(1)
        self.lbl_folder_sum = QLabel()
        frow.addWidget(self.lbl_folder_sum)
        fl.addLayout(frow)
        self.tabs.addTab(ftab, "폴더")
        self._build_ai_tab()
        v.addWidget(self.tabs, 1)
        self._load_roles()

        # 3) 실행 (오른쪽 정렬, 부가 기능은 '더보기' 메뉴)
        brow = QHBoxLayout()
        more = QPushButton("더보기 ▾")
        mm = QMenu(more)
        mm.addAction("프리셋 내보내기 (파일로 저장)…", self._save_preset)
        mm.addAction("프리셋 가져오기 (파일에서)…", self._load_preset)
        mm.addSeparator()
        mm.addAction("앱 보관 (00_PC_Setup에 복사)…", self._archive_app)
        mm.addAction("환경 요약 파일 갱신 (AI 도구용 ENVIRONMENT.json)", self._refresh_environment)
        mm.addAction("AI 도구 온라인 목록 주소…", self._set_ai_feed_url)
        mm.addAction("설치된 앱 관리(제거)…", lambda: open_installed_apps(self))
        mm.addAction("로그 폴더 열기", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.app_log_dir()))))
        mm.addSeparator()
        self.act_log = mm.addAction("실행 로그 보기")
        self.act_log.setCheckable(True)

        mm.addAction("지난 설치 결과…", self.show_last_result)
        mm.addAction("업데이트 확인…", self.check_update_now)
        mm.addAction("정보 / 라이선스…", self._show_about)
        self.chk_dark = mm.addAction("다크 모드")
        self.chk_dark.setCheckable(True)
        self.chk_dark.toggled.connect(lambda on: apply_theme(QApplication.instance(), on))
        more.setMenu(mm)
        self.btn_log = QToolButton()
        self.btn_log.setCheckable(True)
        self.btn_log.setText("로그 ▸")
        self.btn_log.setToolTip("실행 로그 보기/숨기기")
        brow.addWidget(self.btn_log)
        self.btn_update = QPushButton("새 버전")
        self.btn_update.setObjectName("launch")
        self.btn_update.setToolTip("새 버전으로 업데이트합니다. 내 설정과 프리셋은 그대로 유지돼요.")
        self.btn_update.clicked.connect(lambda: self._offer_update(self._update_info))
        self.btn_update.hide()
        self._update_info = None
        self._top_row.addWidget(self.btn_update)
        self._top_row.addWidget(more)
        brow.addStretch(1)
        self.cb_scope = QComboBox()
        for lab, scope in (("폴더 + 프로그램", "both"), ("폴더만", "folders"), ("프로그램만", "programs")):
            self.cb_scope.addItem(lab, scope)
        self.cb_scope.setToolTip("이번에 실행할 범위")
        self.cb_scope.currentIndexChanged.connect(self._on_scope)
        brow.addWidget(self.cb_scope)
        self.btn_preview = QPushButton("미리보기")
        self.btn_preview.setToolTip("실제로 만들 폴더와 설치할 프로그램 목록을 보여줍니다 (아무것도 바꾸지 않음)")
        self.btn_preview.clicked.connect(lambda: self._show_plan(confirm=False))
        brow.addWidget(self.btn_preview)
        self.btn_stop = QPushButton("중지")
        self.btn_stop.setToolTip("지금 설치 중인 프로그램이 끝나면 멈춥니다.")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        brow.addWidget(self.btn_stop)
        self.btn_run = QPushButton("설치 시작")
        self.btn_run.setDefault(True)
        self.btn_run.setObjectName("primary")
        self.btn_run.clicked.connect(lambda: self._show_plan(confirm=True))
        brow.addWidget(self.btn_run)
        v.addLayout(brow)

        prow2 = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setMaximumHeight(8)
        self.progress.setTextVisible(False)
        prow2.addWidget(self.progress, 2)
        self.lbl_result = QLabel("대기 중")
        prow2.addWidget(self.lbl_result, 3)
        v.addLayout(prow2)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(170)
        self.log.setVisible(False)
        v.addWidget(self.log)
        self.btn_log.toggled.connect(self._set_log_visible)
        self.act_log.toggled.connect(lambda on: self.btn_log.setChecked(on))
        if app_settings.load().get("show_log"):
            self.btn_log.setChecked(True)
        self.setCentralWidget(root)

        self.lbl_env = QLabel("환경 확인 중…")
        self.statusBar().addPermanentWidget(self.lbl_env)
        self._on_test_toggled(False)
        self._load_folder_presets()
        if paths.portable_root() and not getattr(self, "_headless", False) and not os.environ.get("PCSM_OFFLINE"):
            from .workers import UpdateCheckWorker
            uw = UpdateCheckWorker()
            uw.signals.done.connect(lambda info, err: self._on_update_checked(info, err, quiet=True))
            self.pool.start(uw)

    # --------------------------------------------------------------- info
    def _show_info(self, it) -> None:
        key = it.data(0, ROLE_KEY) if it is not None else None
        p = self.catalog.by_key(key) if key else None
        if p is None:
            self._info_url = ""
            self.btn_site.setEnabled(False)
            self.btn_launch.setVisible(False)
            self.btn_guide.setVisible(False)
            return
        self._info_key = p.key
        self.btn_guide.setVisible(self.guide_steps(p.key) > 0)
        d = self.detections.get(p.key)
        self.btn_launch.setVisible(bool(d and d.installed))  # 설치된 프로그램에만 표시
        from html import escape
        tags = [INSTALL_TYPE_LABEL[p.install_type]]
        if p.required:
            tags.append("필수")
        tags += [t for t in self._note_for(p, self.mode).split(" · ") if t]
        if p.approx_size_mb is not None:
            tags.append(f"약 {cfg.format_size(p.approx_size_mb)}" + (f" ({p.size_note})" if p.size_note else ""))
        lines = [f"<b>{escape(p.name)}</b> &nbsp;<span style='color:#8b93a1'>{escape(' · '.join(tags))}</span>",
                 escape(p.description or "설명 없음 ('프로그램 목록 관리 ▾ > 추가·수정·삭제'에서 입력할 수 있어요)")]
        extra = self._tooltip_for(p, self.mode).splitlines()
        extra = [x for x in extra if not x.startswith("공식: ")]
        if extra:
            lines.append("<span style='color:#8b93a1'>" + escape(" / ".join(extra)) + "</span>")
        self.lbl_info.setText("<br>".join(lines))
        self._info_url = p.official_url
        self.btn_site.setEnabled(bool(p.official_url))
        self.btn_site.setToolTip(p.official_url)

    # ------------------------------------------------------------ AI 도구 탭
    def _build_ai_tab(self) -> None:
        from ..core import ai_tools
        tab = QWidget()
        al = QVBoxLayout(tab)
        top = QHBoxLayout()
        top.addWidget(QLabel("<b>보기</b>"))
        self.cb_ai_filter = QComboBox()
        for lab, key in (("전체", "all"), ("새로 추가된 것", "new"), ("아티스트", "artist"), ("TA", "ta"),
                         ("개발자", "developer"), ("내 PC에서 실행 (로컬)", "local"), ("바로 설치 가능", "installable")):
            self.cb_ai_filter.addItem(lab, key)
        self.cb_ai_filter.currentIndexChanged.connect(self._fill_ai_tools)
        top.addWidget(self.cb_ai_filter)
        self.btn_ai_refresh = QPushButton("온라인 목록 새로 고침")
        self.btn_ai_refresh.clicked.connect(self._refresh_ai_feed)
        top.addWidget(self.btn_ai_refresh)
        self.lbl_ai_src = QLabel()
        self.lbl_ai_src.setStyleSheet("color: gray;")
        top.addWidget(self.lbl_ai_src, 1)
        al.addLayout(top)
        hint = QLabel("새로 나온 AI 도구를 종류별로 모아 둔 목록이에요. 클릭하면 설명과 회사에서 쓸 때 주의점이 보여요. "
                      "설치할 수 있는 도구는 '프로그램 탭에서 보기'로 체크해서 설치하세요.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        al.addWidget(hint)
        self.tree_ai = QTreeWidget()
        self.tree_ai.setHeaderLabels(["도구", "누구에게", "가격", "회사 사용", "설치"])
        self.tree_ai.setColumnWidth(0, 230)
        self.tree_ai.setColumnWidth(1, 150)
        self.tree_ai.setColumnWidth(2, 170)
        self.tree_ai.setColumnWidth(3, 120)
        self.tree_ai.currentItemChanged.connect(lambda cur, _p: self._show_ai_info(cur))
        al.addWidget(self.tree_ai, 1)
        card = QFrame()
        card.setObjectName("info")
        cl = QHBoxLayout(card)
        self.lbl_ai_info = QLabel("도구를 클릭하면 여기에 설명이 보여요.")
        self.lbl_ai_info.setWordWrap(True)
        cl.addWidget(self.lbl_ai_info, 1)
        self.btn_ai_prog = QPushButton("프로그램 탭에서 보기")
        self.btn_ai_prog.setVisible(False)
        self.btn_ai_prog.clicked.connect(self._ai_goto_program)
        cl.addWidget(self.btn_ai_prog)
        self.btn_ai_site = QPushButton("사이트 열기")
        self.btn_ai_site.setEnabled(False)
        self.btn_ai_site.clicked.connect(lambda: self._ai_tool and QDesktopServices.openUrl(QUrl(self._ai_tool.url)))
        cl.addWidget(self.btn_ai_site)
        al.addWidget(card)
        self._ai_tool = None
        try:
            self.ai_catalog = ai_tools.load()
        except (OSError, ValueError, cfg.ConfigError) as e:
            self.ai_catalog = None
            self.lbl_ai_src.setText(f"AI 도구 목록을 읽지 못했어요: {e}")
        self.ai_tab_index = self.tabs.addTab(tab, "AI 도구")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._fill_ai_tools()
        url = self.ai_feed_url()
        if url and not getattr(self, "_headless", False) and not os.environ.get("PCSM_OFFLINE"):
            from .workers import AiFeedWorker
            w = AiFeedWorker(url)
            w.signals.done.connect(self._on_ai_feed)
            self.pool.start(w)

    def _on_ai_feed(self, cat, err: str) -> None:
        if cat is not None:
            self.ai_catalog = cat
            self._fill_ai_tools()
        elif err:
            self.append_log(f"AI 도구 온라인 목록: {err} (앱에 든 목록 사용)")

    def _ai_new_count(self) -> int:
        from ..core import ai_tools
        c = self.ai_catalog
        if not c:
            return 0
        seen = app_settings.load().get("ai_seen")
        return sum(1 for t in c.tools if ai_tools.is_new(t, seen, c.baseline))

    def _update_ai_tab_title(self) -> None:
        n = self._ai_new_count()
        self.tabs.setTabText(self.ai_tab_index, f"AI 도구 (NEW {n})" if n else "AI 도구")

    def _on_tab_changed(self, index: int) -> None:
        if index == getattr(self, "ai_tab_index", -1) and self.ai_catalog:
            self._fill_ai_tools()  # NEW 표시는 이번에 보여 준 뒤 '본 것'으로 기록
            newest = max((t.added for t in self.ai_catalog.tools), default=self.ai_catalog.baseline)
            app_settings.save(ai_seen=newest)
            self._update_ai_tab_title()

    def _fill_ai_tools(self, _i: int = 0) -> None:
        from ..core import ai_tools
        self.tree_ai.clear()
        c = self.ai_catalog
        if not c:
            return
        seen = app_settings.load().get("ai_seen")
        flt = self.cb_ai_filter.currentData()
        url = self.ai_feed_url()
        self.btn_ai_refresh.setVisible(bool(url))
        self.lbl_ai_src.setText(f"{c.source} · {c.updated_at} 기준 · {len(c.tools)}개")
        known = {p.key for p in self.catalog.programs}
        for kind, kname in c.kinds.items():
            rows = []
            for t in (x for x in c.tools if x.kind == kind):
                new = ai_tools.is_new(t, seen, c.baseline)
                installable = bool(t.program and t.program in known)
                ok = {"all": True, "new": new, "local": t.local, "installable": installable}.get(flt, flt in t.roles)
                if ok:
                    rows.append((t, new, installable))
            if not rows:
                continue
            cat = QTreeWidgetItem([f"{kname} ({len(rows)})"])
            f = cat.font(0)
            f.setBold(True)
            cat.setFont(0, f)
            self.tree_ai.addTopLevelItem(cat)
            for t, new, installable in rows:
                it = QTreeWidgetItem(cat, [("NEW  " if new else "") + t.name,
                                           " · ".join(ai_tools.ROLES[r] for r in t.roles), t.price,
                                           "내 PC에서만" if t.local else "외부 전송",
                                           "설치 가능" if installable else "웹 / 직접"])
                it.setData(0, ROLE_KEY, t.key)
                if new:
                    it.setForeground(0, QBrush(QColor("#2f7de1")))
                it.setForeground(3, QBrush(QColor("#16a34a" if t.local else "#d08a1c")))
                if installable:
                    it.setForeground(4, QBrush(QColor("#16a34a")))
            cat.setExpanded(True)
        self._update_ai_tab_title()

    def _show_ai_info(self, it) -> None:
        from html import escape
        key = it.data(0, ROLE_KEY) if it is not None else None
        t = next((x for x in self.ai_catalog.tools if x.key == key), None) if key and self.ai_catalog else None
        self._ai_tool = t
        self.btn_ai_site.setEnabled(t is not None)
        if t is None:
            self.btn_ai_prog.setVisible(False)
            return
        self.lbl_ai_info.setText(f"<b>{escape(t.name)}</b> &nbsp;<span style='color:#8b93a1'>{escape(t.price)}</span><br>"
                                 f"{escape(t.description)}<br><span style='color:#8b93a1'>회사 사용: "
                                 f"{escape(t.company_note)}</span>")
        self.btn_ai_prog.setVisible(bool(t.program and t.program in self.items_by_key))

    def _ai_goto_program(self) -> None:
        t = self._ai_tool
        it = self.items_by_key.get(t.program) if t and t.program else None
        if it is None:
            return
        self.tabs.setCurrentIndex(0)
        if self.cb_filter.currentData() != "all":
            self.cb_filter.setCurrentIndex(0)
        self.tree_prog.setCurrentItem(it)
        self.tree_prog.scrollToItem(it)

    def ai_feed_url(self) -> str:
        """온라인 목록 주소. 설정에 없으면 기본(GitHub 공개 저장소), 빈 값이면 사용 안 함."""
        from ..core import ai_tools
        v = app_settings.load().get("ai_feed_url")
        return ai_tools.DEFAULT_FEED_URL if v is None else str(v)

    def _set_ai_feed_url(self) -> None:
        cur = self.ai_feed_url()
        url, ok = QInputDialog.getText(self, "AI 도구 온라인 목록",
                                       "목록 파일(ai_tools.json) 주소 (https://…, 비우면 앱에 든 목록만 사용):", text=cur)
        if not ok:
            return
        url = url.strip()
        if url and not cfg.URL_RE.match(url):
            QMessageBox.warning(self, "AI 도구 목록", "https:// 로 시작하는 주소를 넣어 주세요.")
            return
        app_settings.save(ai_feed_url=url)
        if url:
            self._refresh_ai_feed()
        else:
            self._fill_ai_tools()

    def _refresh_ai_feed(self) -> None:
        from ..core import ai_tools
        url = self.ai_feed_url()
        try:
            self.ai_catalog = ai_tools.fetch(url)
            self.append_log(f"AI 도구 온라인 목록 갱신: {self.ai_catalog.updated_at}")
        except cfg.ConfigError as e:
            self.append_log(str(e))
            if not getattr(self, "_headless", False):
                QMessageBox.warning(self, "AI 도구 목록", str(e))
        self._fill_ai_tools()

    def _set_log_visible(self, on: bool) -> None:
        self.log.setVisible(on)
        self.btn_log.setText("로그 ▾" if on else "로그 ▸")
        if self.act_log.isChecked() != on:
            self.act_log.setChecked(on)
        app_settings.save(show_log=on)

    def launch_program(self, key: str) -> str:
        """설치된 프로그램 실행 (시작 메뉴 바로가기 → 실행 파일 → 설치 폴더). 반환: 결과 메시지."""
        from ..core.launcher import find_launch_target
        try:
            p = self.catalog.by_key(key)
        except KeyError:
            return "프로그램을 찾을 수 없습니다"
        target = find_launch_target(p, self.detections.get(key))
        if target is None:
            msg = f"{p.name}: 실행할 파일을 찾지 못했어요. 시작 메뉴에서 실행해 주세요."
        else:
            from ..core import elevation
            if not (elevation.is_elevated() and elevation.open_unelevated(target)):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
            msg = f"{p.name} 실행: {target}" if not target.is_dir() else f"{p.name}: 실행 파일 대신 설치 폴더를 열었어요 ({target})"
        self.append_log(msg)
        return msg

    def _is_installed(self, key: str | None) -> bool:
        d = self.detections.get(key) if key else None
        return bool(d and d.installed)

    def _on_prog_double_click(self, it, col: int) -> None:
        key = it.data(0, ROLE_KEY) if it is not None else None
        if col != COL_NAME and self._is_installed(key):
            self.launch_program(key)

    def prog_menu_actions(self, key: str) -> list[tuple[str, object]]:
        p = self.catalog.by_key(key)
        acts: list[tuple[str, object]] = []
        if self._is_installed(key):
            acts.append(("실행", lambda: self.launch_program(key)))
            d = self.detections.get(key)
            if d and d.path:
                folder = Path(d.path) if Path(d.path).is_dir() else Path(d.path).parent
                acts.append(("설치 폴더 열기", lambda f=folder: QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))))
        if self.guide_steps(key):
            acts.append(("단계별 안내 보기", lambda: self.show_guide(key)))
        if p.official_url.startswith("https://"):
            acts.append(("공식 사이트 열기", lambda u=p.official_url: QDesktopServices.openUrl(QUrl(u))))
        return acts

    # ------------------------------------------------------------ 설치 후 할 일
    def _guide_data(self) -> dict:
        if getattr(self, "_guides_cache", None) is None:
            from ..core import guides
            self._guides_cache = guides.load_guides()
        return self._guides_cache

    def guide_steps(self, key: str) -> int:
        """설치 후 할 일 단계 수 (guides.json 안내 또는 post_install). 없으면 0."""
        from ..core import guides
        try:
            p = self.catalog.by_key(key)
        except KeyError:
            return 0
        if not guides.has_steps(p, self._guide_data()):
            return 0
        t = self.target()
        return len(guides.build_guide(p, t.year_root if t else None, self._guide_data()).steps)

    def show_guide(self, key: str):
        from ..core import elevation, guides
        from .dialogs import GuideDialog
        try:
            p = self.catalog.by_key(key)
        except KeyError:
            return None
        t = self.target()
        g = guides.build_guide(p, t.year_root if t else None, self._guide_data())
        dlg = GuideDialog(g, launcher=self.launch_program, elevated=elevation.is_elevated(), parent=self)
        dlg.setAttribute(Qt.WA_DeleteOnClose, True)
        self._guide_dlg = dlg
        if not getattr(self, "_headless", False):
            dlg.show()
        return dlg

    def _prog_context_menu(self, pos) -> None:
        it = self.tree_prog.itemAt(pos)
        key = it.data(0, ROLE_KEY) if it is not None else None
        if not key:
            return
        m = QMenu(self)
        for label, fn in self.prog_menu_actions(key):
            m.addAction(label, fn)
        if not m.isEmpty():
            m.exec(self.tree_prog.viewport().mapToGlobal(pos))

    def _launch_selected(self) -> None:
        key = getattr(self, "_info_key", None)
        if key:
            msg = self.launch_program(key)
            if "찾지 못했" in msg and not getattr(self, "_headless", False):
                QMessageBox.information(self, "실행", msg)

    def _open_site(self) -> None:
        if self._info_url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(self._info_url))

    # ------------------------------------------------------------- status
    def _update_status(self) -> None:
        if not hasattr(self, "card_pc"):
            return
        visible = [p for p in self.catalog.programs if p.visible_in(self.mode)]
        dets = [self.detections.get(p.key) for p in visible]
        inst = sum(1 for d in dets if d and d.installed)
        missing = sum(1 for d in dets if d and d.installed is False)
        unknown = len(visible) - inst - missing
        if not self.detections:
            self.card_pc.set("검사 중…", f"목록 {len(visible)}개")
        else:
            upd = sum(1 for p in visible if (d := self.detections.get(p.key)) and d.installed
                      and (self.update_state(p.key) or ("",))[0] == "update")
            self.card_pc.set(f"{inst} / {len(visible)}", f"미설치 {missing}" + (f" · 확인 불가 {unknown}" if unknown else "")
                             + (f" · 업데이트 {upd}" if upd else ""),
                             "#16a34a" if inst else None)
        sel = [p for p, _ in self.selected_programs()]
        already = sum(1 for p in sel if (d := self.detections.get(p.key)) and d.installed)
        manual = sum(1 for p in sel if p.install_type == "MANUAL")
        need_mb, free_mb, drive = self.install_space(sel)
        space = f"약 {cfg.format_size(need_mb)} 필요" if need_mb else ""
        if space and free_mb is not None:
            space += f" · {drive} 남은 {cfg.format_size(free_mb)}"
        short = free_mb is not None and need_mb > free_mb * 0.9
        self.card_todo.set(f"{len(sel) - already}개", f"선택 {len(sel)} · 이미 설치 {already}"
                           + (f" · 직접 설치 {manual}" if manual else "") + (f"\n{space}" if space else ""),
                           "#dc2626" if short else "#3b82f6")
        if self.plan is not None:
            self.card_folder.set(f"{self.plan.count(Check.TODO)}개", f"이미 있음 {self.plan.count(Check.DONE)}"
                                 + (f" · 충돌 {self.plan.count(Check.CONFLICT)}" if self.plan.count(Check.CONFLICT) else ""))
        else:
            self.card_folder.set("-", "생성 위치를 선택하세요")
        c = self._run_counts
        detail = " · ".join(f"{RESULT_LABEL[k]} {c[k]}" for k in (Status.SUCCESS, Status.FAILED, Status.ALREADY_EXISTS,
                                                                  Status.NEEDS_SETUP, Status.MANUAL_REQUIRED) if c[k])
        head, sub = self._run_text
        color = "#dc2626" if c[Status.FAILED] else ("#16a34a" if head.startswith("완료") else None)
        self.card_run.set(head, detail or sub, color)

    def _apply_filter(self) -> None:
        if not hasattr(self, "cb_filter"):
            return
        mode = self.cb_filter.currentData()
        root = self.tree_prog.invisibleRootItem()
        for ci in range(root.childCount()):
            cat = root.child(ci)
            shown = 0
            for i in range(cat.childCount()):
                it = cat.child(i)
                key = it.data(0, ROLE_KEY)
                d = self.detections.get(key)
                ok = {"all": True,
                      "update": bool(d and d.installed and (self.update_state(key) or ("",))[0] == "update"),
                      "selected": it.checkState(COL_NAME) == Qt.Checked,
                      "missing": not (d and d.installed),
                      "installed": bool(d and d.installed)}[mode]
                it.setHidden(not ok)
                shown += ok
            cat.setHidden(shown == 0)
            if mode != "all" and shown:
                cat.setExpanded(True)

    @staticmethod
    def _step_label(num: str, text: str) -> QLabel:
        lab = QLabel(f"<span style='color:#3b82f6; font-weight:bold;'>{num}</span>&nbsp; <b>{text}</b>")
        return lab

    # ------------------------------------------------------------ helpers
    @property
    def mode(self) -> str:
        return "company" if self.rb_company.isChecked() else "personal"

    def append_log(self, msg: str) -> None:
        self.log.appendPlainText(f"[{datetime.now():%H:%M:%S}] {msg}")
        if hasattr(self, "btn_log") and not self.btn_log.isChecked():
            self.statusBar().showMessage(msg, 8000)  # 로그를 닫아 둔 상태에서도 최근 한 줄은 아래에 잠깐 표시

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
        self.ed_test.setVisible(on)
        self.btn_browse.setVisible(on)
        self.ed_test.setEnabled(on)
        self.cb_drive.setEnabled(not on)
        self.refresh_preview()

    def install_root(self) -> str | None:
        t = self.ed_install_root.text().strip() if hasattr(self, "ed_install_root") else ""
        if not t:
            return None
        try:
            return winget_mod.check_location(t)
        except ValueError:
            return None

    def _on_install_root(self) -> None:
        t = self.ed_install_root.text().strip()
        if t and self.install_root() is None:
            self.lbl_install_root.setText("<span style='color:#dc2626'>경로가 올바르지 않습니다 (예: D:\\Programs)</span>")
            return
        self.lbl_install_root.setText("지원하는 프로그램만 이 위치를 따릅니다" if t else "각 프로그램의 기본 위치에 설치합니다")
        app_settings.save(install_root=self.install_root() or "")

    def _browse_install_root(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "프로그램 설치 위치", self.ed_install_root.text() or "C:\\")
        if d:
            self.ed_install_root.setText(d.replace("/", "\\"))
            self._on_install_root()

    def _browse_test(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "테스트 경로 선택", self.ed_test.text())
        if d:
            self.ed_test.setText(d)
            self.chk_test.setChecked(True)
            self.refresh_preview()

    def _root_name(self) -> str:
        """최상위 폴더 이름 ("" = 드라이브 바로 아래). 이름이 잘못되면 ConfigError."""
        return check_root_name(self.ed_root.text())

    def _root_invalid(self) -> bool:
        try:
            self._root_name()
            return False
        except cfg.ConfigError:
            return True

    # ------------------------------------------------------- folder preset
    def _load_folder_presets(self) -> None:
        self.cb_fpreset.clear()
        self.cb_fpreset.addItem("내 구조 (직접 편집한 것)", folder_presets.MINE)
        try:
            self.folder_presets = folder_presets.load()
        except cfg.ConfigError as e:
            self.folder_presets = []
            self.lbl_fpreset.setText(f"폴더 구조 프리셋 오류: {e}")
        for fp in self.folder_presets:
            self.cb_fpreset.addItem(fp.name + ("  · 내 프리셋" if fp.custom else ""), fp.key)
            self.cb_fpreset.setItemData(self.cb_fpreset.count() - 1, fp.description, Qt.ToolTipRole)
        want = app_settings.load().get("folder_preset", folder_presets.MINE)
        idx = self.cb_fpreset.findData(want)
        self.cb_fpreset.setCurrentIndex(max(idx, 0))

    def _ask_name(self, title: str) -> str | None:
        if getattr(self, "_headless", False):
            return getattr(self, "_test_preset_name", None)
        name, ok = QInputDialog.getText(self, title, "프리셋 이름 (40자 이내)")
        return name.strip() if ok and name.strip() else None

    def _info(self, title: str, msg: str, error: bool = False) -> None:
        self.append_log(msg)
        if not getattr(self, "_headless", False):
            (QMessageBox.warning if error else QMessageBox.information)(self, title, msg)

    def _save_role_preset(self) -> None:
        keys = [p.key for p, _ in self.selected_programs()]
        if not keys:
            self._info("프리셋 저장", "체크된 프로그램이 없습니다.", True)
            return
        name = self._ask_name("현재 선택을 내 프리셋으로 저장")
        if not name:
            return
        try:
            r = role_presets.add_custom(name, keys)
        except cfg.ConfigError as e:
            self._info("프리셋 저장", str(e), True)
            return
        self._load_roles()
        self.cb_role.setCurrentIndex(self.cb_role.findData(r.key))
        self.lbl_role.setText(f"'{name}' 프리셋 저장 ({len(keys)}개)")
        self.append_log(f"역할 프리셋 저장: {name} ({len(keys)}개)")

    def _delete_role_preset(self) -> None:
        key = self.cb_role.currentData()
        r = next((x for x in self.roles if x.key == key), None)
        if r is None or not r.custom:
            self._info("프리셋 삭제", "내가 저장한 프리셋을 먼저 고르세요. 기본 프리셋은 삭제할 수 없습니다.", True)
            return
        if not getattr(self, "_headless", False) and QMessageBox.question(
                self, "프리셋 삭제", f"'{r.name}' 프리셋을 목록에서 지울까요? (설치된 프로그램과는 무관)") != QMessageBox.Yes:
            return
        role_presets.delete_custom(key)
        self._load_roles()
        self.append_log(f"역할 프리셋 삭제: {r.name}")

    def _save_folder_preset(self) -> None:
        name = self._ask_name("현재 폴더 구조를 내 프리셋으로 저장")
        if not name:
            return
        layout, _ = self.current_layout()
        try:
            fp = folder_presets.add_custom(name, layout)
        except cfg.ConfigError as e:
            self._info("프리셋 저장", str(e), True)
            return
        self._load_folder_presets()
        self.cb_fpreset.setCurrentIndex(self.cb_fpreset.findData(fp.key))
        self._on_folder_preset()
        self.append_log(f"폴더 구조 프리셋 저장: {name}")

    def _delete_folder_preset(self) -> None:
        key = self.cb_fpreset.currentData()
        fp = next((x for x in getattr(self, "folder_presets", []) if x.key == key), None)
        if fp is None or not fp.custom:
            self._info("프리셋 삭제", "내가 저장한 폴더 구조 프리셋을 먼저 고르세요. 기본 프리셋은 삭제할 수 없습니다.", True)
            return
        if not getattr(self, "_headless", False) and QMessageBox.question(
                self, "프리셋 삭제", f"'{fp.name}' 프리셋을 목록에서 지울까요? (디스크의 폴더는 그대로)") != QMessageBox.Yes:
            return
        folder_presets.delete_custom(key)
        self._load_folder_presets()
        self.cb_fpreset.setCurrentIndex(0)
        self._on_folder_preset()
        self.append_log(f"폴더 구조 프리셋 삭제: {fp.name}")

    def _on_folder_preset(self, _index: int = 0) -> None:
        app_settings.save(folder_preset=self.cb_fpreset.currentData())
        self.refresh_preview()

    def current_layout(self):
        """지금 고른 폴더 구조 (프리셋 또는 내 구조). 반환: (ModeConfig, 설명 문구)."""
        key = self.cb_fpreset.currentData() if hasattr(self, "cb_fpreset") else folder_presets.MINE
        base = self.modes[self.mode]
        fp = next((p for p in getattr(self, "folder_presets", []) if p.key == key), None)
        if fp is None:
            return base, "'폴더 구조 편집…'에서 직접 바꾼 구조"
        layout, removed = folder_presets.build_mode(fp, self.mode, base)
        note = fp.description + (f" · 회사 PC라 {', '.join(removed)} 제외" if removed else "")
        return layout, note

    def _on_root_name(self) -> None:
        try:
            name = check_root_name(self.ed_root.text())
        except cfg.ConfigError as e:
            QMessageBox.warning(self, "폴더 이름", str(e)) if not getattr(self, "_headless", False) else None
            return
        app_settings.save(root_name=name)
        self.refresh_preview()

    def target(self) -> FolderTarget | None:
        try:
            name = self._root_name()
        except cfg.ConfigError:
            return None
        if self.chk_test.isChecked():
            t = self.ed_test.text().strip()
            return FolderTarget(Path(t), self.sp_year.value(), name) if t else None
        root = self.cb_drive.currentData()
        return FolderTarget(Path(root), self.sp_year.value(), name) if root else None

    # ------------------------------------------------------------ folders
    def refresh_preview(self) -> None:
        if not hasattr(self, "tree_folders"):
            return
        t = self.target()
        self.tree_folders.clear()
        if t is None:
            self.plan = None
            self.lbl_target.setText("최상위 폴더 이름을 확인하세요" if self._root_invalid() else "대상 경로를 선택하세요")
            self.lbl_folder_sum.setText("")
            return
        tag = " [테스트 경로]" if self.chk_test.isChecked() else ""
        kind = "" if t.folder_name is None else (" [드라이브 바로 아래]" if t.folder_name == "" else "")
        self.lbl_target.setText(f"대상: <b>{t.year_root}</b>{tag}{kind}")
        lib_path = self._effective_library_path()
        layout, note = self.current_layout()
        self.lbl_fpreset.setText(note)
        self.plan = build_folder_plan(layout, t, self.templates_dir, lib_path)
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
        self.tabs.setTabText(1, f"폴더 (새로 {self.plan.count(Check.TODO)}개)")
        self._update_status()
        self.lbl_library.setText("\n".join(self.plan.notes))
        self.btn_library.setVisible(self.mode == "personal" and layout.library.enabled)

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
                it.setText(COL_NAME, p.name)
                if p.required:
                    it.setText(COL_REQ, "✔")
                    it.setTextAlignment(COL_REQ, Qt.AlignCenter)
                    it.setForeground(COL_REQ, QBrush(QColor("#2e9d5b")))
                    it.setToolTip(COL_REQ, "필수 프로그램 (기본으로 선택됨)")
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
                it.setText(COL_NOTE, p.description)
                it.setToolTip(COL_NAME, p.description)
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
            # 체크된 항목이 있는 카테고리만 펼쳐서 한눈에 보이게 한다
            top.setExpanded(any(top.child(i).checkState(COL_NAME) == Qt.Checked for i in range(top.childCount())))
        self.tree_prog.blockSignals(False)
        self.btn_save_defaults.setVisible(mode == "personal")
        self.btn_approval.setVisible(mode == "company")
        if mode == "company":
            n_ok = sum(1 for p in self.catalog.programs if p.company_candidate and p.company_approval == "APPROVED")
            self.lbl_mode_hint.setText(
                f"회사 PC: 회사에서 승인한 프로그램만 고를 수 있어요 (현재 {n_ok}개). "
                "승인 상태는 '프로그램 목록 관리 ▾'에서 바꿉니다.")
        else:
            self.lbl_mode_hint.setText("설치할 프로그램을 체크하세요. 체크를 빼면 이번 설치에서만 빠집니다. "
                                       "프로그램을 클릭하면 아래에 설명이 보이고, 설치된 프로그램은 더블클릭이나 오른쪽 클릭으로 실행할 수 있어요.")
        self._update_prog_summary()
        self._apply_filter()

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

    def set_all_checked(self, on: bool) -> int:
        """목록에 보이는(필터 통과) 선택 가능한 프로그램을 모두 체크/해제. 바뀐 개수를 돌려준다."""
        n = 0
        self.tree_prog.blockSignals(True)
        for it in self.items_by_key.values():
            if it.isHidden() or (it.parent() and it.parent().isHidden()) or not (it.flags() & Qt.ItemIsEnabled):
                continue
            want = Qt.Checked if on else Qt.Unchecked
            if it.checkState(COL_NAME) != want:
                it.setCheckState(COL_NAME, want)
                n += 1
        self.tree_prog.blockSignals(False)
        self.tree_prog.viewport().update()
        self._update_prog_summary()
        return n

    def _on_prog_item_changed(self, *_):
        self._update_prog_summary()

    def selected_programs(self) -> list[tuple[cfg.Program, str | None]]:
        out = []
        for key, it in self.items_by_key.items():
            if it.checkState(COL_NAME) == Qt.Checked:
                cb = self.version_combos.get(key)
                out.append((self.catalog.by_key(key), cb.currentData() if cb else None))
        return out

    def selection_groups(self):
        """선택한 프로그램을 묶음별로: [(이름, 색, [(프로그램 이름, 버전, 분류, 용량)])]"""
        cat_name = {c.key: c.name for c in self.catalog.categories}
        groups = {"auto": [], "semi": [], "manual": [], "done": []}
        for p, ver in self.selected_programs():
            vlabel = next((v.label for v in p.versions if v.key == (ver or p.default_version)), "")
            row = (p.name, vlabel, cat_name.get(p.category, p.category),
                   cfg.format_size(p.approx_size_mb) if p.approx_size_mb else "")
            d = self.detections.get(p.key)
            if d and d.installed:
                groups["done"].append(row[:3] + ("",))
            elif p.install_type == "MANUAL":
                groups["manual"].append(row)
            elif p.install_type == "SEMI_AUTO":
                groups["semi"].append(row)
            else:
                groups["auto"].append(row)
        return [("새로 설치 · 자동", "#16a34a", groups["auto"]),
                ("새로 설치 · 설치 후 로그인 필요", "#d97706", groups["semi"]),
                ("직접 설치 (공식 사이트 안내만)", "#6366f1", groups["manual"]),
                ("이미 설치됨 · 건너뜀", "#8a8f98", groups["done"])]

    def show_selection(self) -> None:
        groups = self.selection_groups()
        total = sum(len(r) for _, _, r in groups)
        new = len(groups[0][2]) + len(groups[1][2])
        need, free, drive = self.install_space([p for p, _ in self.selected_programs()])
        summary = (f"<b>선택 {total}개</b> · 자동으로 새로 설치 {new}개 · 직접 설치 {len(groups[2][2])}개 · "
                   f"이미 설치 {len(groups[3][2])}개")
        if need:
            summary += f"<br>예상 용량 약 {cfg.format_size(need)}" + (
                f" · {drive} 남은 공간 {cfg.format_size(free)}" if free is not None else "")
        summary += "<br><span style='color:#8a8f98'>보기만 하는 창이에요. 빼고 싶은 건 목록에서 체크를 해제하세요.</span>"
        dlg = SelectionDialog(groups, summary, self)
        self._last_selection_dialog = dlg
        if not getattr(self, "_headless", False):
            dlg.exec()

    def _update_prog_summary(self) -> None:
        sel = self.selected_programs()
        c = Counter(p.install_type for p, _ in sel)
        self.lbl_prog_sum.setText(f"자동 {c['AUTO']} · 자동+로그인 {c['SEMI_AUTO']} · 직접 설치 {c['MANUAL']}")
        self.tabs.setTabText(0, f"프로그램 (선택 {len(sel)}개)")
        self._update_status()

    def _apply_selection_defaults(self) -> None:
        self._rebuild_programs()
        if hasattr(self, "cb_role"):
            self.cb_role.setCurrentIndex(0)
            self.lbl_role.clear()

    # ----------------------------------------------------------- role preset
    def _load_roles(self) -> None:
        self.cb_role.clear()
        self.cb_role.addItem("기본값 (직접 고르기)", None)
        try:
            self.roles = role_presets.load()
        except cfg.ConfigError as e:
            self.roles = []
            self.lbl_role.setText(f"역할 프리셋 오류: {e}")
        for r in self.roles:
            self.cb_role.addItem(r.name + ("  · 내 프리셋" if r.custom else ""), r.key)
            self.cb_role.setItemData(self.cb_role.count() - 1, r.description, Qt.ToolTipRole)

    def _on_role_selected(self, index: int) -> None:
        key = self.cb_role.itemData(index)
        role = next((r for r in self.roles if r.key == key), None)
        if role is None:
            return
        self.apply_role(role)

    def apply_role(self, role, ask_add_missing: bool = True) -> None:
        res = role_presets.resolve(role, self.catalog, self.mode)
        addable = [k for k in res.missing if k in {p["key"] for p in store.load_defaults_dict()["programs"]}]
        if addable and ask_add_missing and not getattr(self, "_headless", False):
            names = ", ".join(addable)
            ans = QMessageBox.question(
                self, "목록에 없는 프로그램",
                f"'{role.name}' 프리셋의 프로그램 {len(addable)}개가 내 프로그램 목록에 없습니다.\n{names}\n\n"
                "기본 목록에서 내 목록에 추가할까요? (기존 항목은 바뀌지 않고, 저장 전에 백업합니다)")
            if ans == QMessageBox.Yes:
                data, added = store.add_from_defaults(self.catalog_data, addable)
                if added and self._save_catalog(data):
                    self.append_log(f"기본 목록에서 추가: {', '.join(added)}")
                    res = role_presets.resolve(role, self.catalog, self.mode)
        versions = {k: cb.currentData() for k, cb in self.version_combos.items()}
        choices = {k: ProgramChoice(selected=k in res.keys, version=versions.get(k))
                   for k in (p.key for p in self.catalog.programs)}
        self._rebuild_programs(choices)
        msg = f"{role.name}: {len(res.keys)}개 선택"
        if res.not_selectable:
            msg += f" · 이 모드에서 선택 불가 {len(res.not_selectable)}개"
            if self.mode == "company":
                msg += " (회사 미승인)"
        if res.missing:
            msg += f" · 목록에 없음 {len(res.missing)}개"
        if role.key != "all":
            msg += " · 협업/메신저는 팀에서 쓰는 것만 직접 체크"
        self.lbl_role.setText(msg)
        self.append_log(msg)

    def _save_catalog(self, data: dict) -> bool:
        try:
            self.catalog, backup = store.save_active(data, previous=self.catalog_data)
        except (cfg.ConfigError, OSError) as e:
            QMessageBox.critical(self, "저장 실패", str(e))
            return False
        self.catalog_data = store.load_active_dict()
        self.append_log(f"프로그램 목록 저장 (백업: {backup})")
        return True

    def _save_personal_defaults(self) -> None:
        import copy
        keys = {p.key for p, _ in self.selected_programs()}
        data = copy.deepcopy(self.catalog_data)
        for p in data["programs"]:
            if p.get("available", {}).get("personal", True):
                p.setdefault("default_selected", {})["personal"] = p["key"] in keys
        if self._save_catalog(data):
            QMessageBox.information(self, "저장됨", f"개인 PC 기본 선택 {len(keys)}개를 저장했습니다.")

    def _edit_approvals(self) -> None:
        import copy
        dlg = ApprovalDialog(self.catalog.programs, self)
        if dlg.exec():
            vals = dlg.values()
            data = copy.deepcopy(self.catalog_data)
            for p in data["programs"]:
                if p["key"] in vals:
                    p.setdefault("company", {})["approval"] = vals[p["key"]]
            if self._save_catalog(data):
                self._rebuild_programs()

    def _open_manager(self) -> None:
        if self.running:
            return
        choices = self.current_preset().programs
        dlg = ProgramManagerDialog(self.catalog_data, self)
        dlg.exec()
        if dlg.saved:
            self.catalog_data = store.load_active_dict()
            self.catalog = cfg.parse_catalog(self.catalog_data)
            self._rebuild_programs(choices)
            self.append_log("프로그램 목록이 변경되어 화면을 새로 고쳤습니다")
            self.start_detection()

    # ---------------------------------------------------------- detection
    def start_detection(self) -> None:
        progs = [p for p in self.catalog.programs if p.visible_in(self.mode)]
        self.btn_detect.setEnabled(False)
        self.append_log(f"설치 상태 검사 시작 ({len(progs)}개)")
        w = DetectWorker(progs, client=getattr(self, "_winget_client", None))
        w.signals.one.connect(self._on_detected)
        w.signals.listed.connect(self._on_listed)
        w.signals.done.connect(self._on_detect_done)
        self.pool.start(w)

    def _on_detected(self, key: str, d: Detection) -> None:
        self.detections[key] = d
        self._show_detection(key)

    def _on_listed(self, listed) -> None:
        self.winget_listed = listed
        for key in self.items_by_key:
            self._show_detection(key)
        self._update_status()
        if listed is None:
            self.append_log("최신 버전 확인 실패 (winget list) — 설치 여부만 표시합니다")
        else:
            matched = [k for k in self.items_by_key if (self.update_state(k) or ("",))[0] in ("latest", "update")]
            names = ", ".join(self.catalog.by_key(k).name for k in matched)
            self.append_log(f"최신 버전 확인: winget 연결 {len(listed)}개, 업데이트 있음 {sum(1 for x in listed if x.available)}개"
                            f" · 목록과 일치 {len(matched)}개" + (f" ({names})" if names else ""))
            unmatched = [x.id for x in listed if not any(
                winget_mod.match_listed([x], wid) for p in self.catalog.programs for wid in p.all_winget_ids())]
            if unmatched:
                self.append_log("winget 연결 중 목록에 없는 ID: " + ", ".join(unmatched[:30]))

    def update_state(self, key: str) -> tuple[str, str] | None:
        """설치된 프로그램의 최신 여부. 반환: ('latest'|'update'|'unknown', 새 버전) / 확인 전이면 None."""
        listed = getattr(self, "winget_listed", None)
        if listed is None:
            return None
        try:
            p = self.catalog.by_key(key)
        except KeyError:
            return None
        ids = p.all_winget_ids() if p else []
        for pid in ids:
            m = winget_mod.match_listed(listed, pid)
            if m:
                return ("update", m.available) if m.available else ("latest", "")
        return ("unknown", "")

    def _on_detect_done(self) -> None:
        self.btn_detect.setEnabled(True)
        self._update_status()
        self._apply_filter()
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
        tip_extra = ""
        if d.installed:
            up = self.update_state(key)
            text, color = f"설치됨 {d.version}".strip(), "#2e9d5b"
            if up and up[0] == "latest":
                text += " · 최신"
            elif up and up[0] == "update":
                text, color = f"업데이트 있음 {d.version} → {up[1]}".replace("  ", " "), "#2f7de1"
                tip_extra = f"새 버전 {up[1]}이 있습니다 (winget 기준)"
            elif up and up[0] == "unknown":
                tip_extra = "winget으로 연결되지 않은 프로그램이라 최신 여부를 확인할 수 없습니다 (직접 설치·스토어 앱 등)"
            it.setText(COL_STATUS, text)
            it.setForeground(COL_STATUS, QBrush(QColor(color)))
        elif d.installed is False:
            up = self.update_state(key)
            if up and up[0] in ("latest", "update"):
                # 프로그램은 못 찾았는데 winget 목록에는 있음 → 지워진 뒤 남은 설치 기록일 가능성
                it.setText(COL_STATUS, "미설치 · 기록 남음")
                tip_extra = ("이 PC에서 프로그램을 찾지 못했지만 Windows 설치 기록(winget 목록)에는 남아 있어요.\n"
                             "이대로 설치하면 winget이 '이미 설치됨'으로 건너뛸 수 있어요. "
                             "Windows '설치된 앱'에서 이 항목을 제거한 뒤 설치하세요.")
            else:
                it.setText(COL_STATUS, "미설치")
            it.setForeground(COL_STATUS, QBrush(QColor("#d08a1c")))
        else:
            it.setText(COL_STATUS, "확인 불가")
        it.setToolTip(COL_STATUS, "\n".join(x for x in (tip_extra, d.message, d.path) if x))
        it.setText(COL_PATH, d.path)
        it.setToolTip(COL_PATH, d.path)

    # -------------------------------------------------------------- preset
    def current_preset(self) -> SetupPreset:
        progs = {}
        for key, it in self.items_by_key.items():
            cb = self.version_combos.get(key)
            progs[key] = ProgramChoice(it.checkState(COL_NAME) == Qt.Checked, cb.currentData() if cb else None)
        from dataclasses import asdict
        key = self.cb_fpreset.currentData() if hasattr(self, "cb_fpreset") else ""
        fp_name = self.cb_fpreset.currentText().replace("  · 내 프리셋", "") if key else ""
        layout = self.current_layout()[0]
        lib = asdict(layout.library) if layout.library.enabled else {}
        return SetupPreset(mode=self.mode, drive=self.cb_drive.currentData(), year=self.sp_year.value(),
                           test_root=self.ed_test.text() if self.chk_test.isChecked() else None,
                           use_year=False, root_name=self.ed_root.text().strip(), programs=progs,
                           folder_preset=key or "", folder_preset_name=fp_name, folders=list(layout.folders),
                           library=lib, install_root=self.ed_install_root.text().strip())

    def _preset_dir(self) -> Path:
        t = self.target()
        if t and (t.year_root / "00_PC_Setup" / "Configs").is_dir():
            return t.year_root / "00_PC_Setup" / "Configs"
        d = paths.user_data_dir() / "Presets"
        d.mkdir(exist_ok=True)
        return d

    def _save_preset(self) -> None:
        start = str(self._preset_dir() / default_preset_name(self.mode))
        fn, _ = QFileDialog.getSaveFileName(self, "프리셋 내보내기", start, "JSON (*.json)",
                                            options=QFileDialog.DontConfirmOverwrite)
        if not fn:
            return
        try:
            path = save_preset(self.current_preset(), Path(fn))
        except FileExistsError:
            QMessageBox.warning(self, "저장 안 함", "같은 이름의 파일이 이미 있습니다. 기존 파일을 덮어쓰지 않으니 다른 이름을 지정하세요.")
            return
        self.append_log(f"프리셋 내보냄: {path}")

    def _load_preset(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(self, "프리셋 가져오기", str(self._preset_dir()), "JSON (*.json)")
        if fn:
            try:
                self.apply_preset(load_preset(Path(fn)))
            except (cfg.ConfigError, OSError) as e:
                QMessageBox.critical(self, "불러오기 실패", str(e))
                return
            self.append_log(f"프리셋 가져옴: {fn}")

    def apply_preset(self, preset: SetupPreset) -> None:
        self.mode_group.blockSignals(True)
        (self.rb_company if preset.mode == "company" else self.rb_personal).setChecked(True)
        self.mode_group.blockSignals(False)
        self.sp_year.blockSignals(True)
        self.sp_year.setValue(preset.year)
        self.sp_year.blockSignals(False)
        self.ed_root.setText(str(preset.year) if preset.use_year else preset.root_name)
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
        if preset.install_root and hasattr(self, "ed_install_root"):
            self.ed_install_root.setText(preset.install_root)
            app_settings.save(install_root=preset.install_root)
        self._apply_folder_from_preset(preset)
        self._rebuild_programs(preset.programs)
        self.refresh_preview()

    def _apply_folder_from_preset(self, preset: SetupPreset) -> None:
        """프리셋의 폴더 구조를 고른다. 이 PC에 같은 폴더 구조 프리셋이 없으면 폴더 목록으로 '내 프리셋'을 만든다."""
        if not (preset.folder_preset or preset.folders):
            return
        key = preset.folder_preset
        idx = self.cb_fpreset.findData(key) if key and key != folder_presets.MINE else -1
        if idx < 0 and preset.folders:
            name = (preset.folder_preset_name or "가져온 구조").strip()
            existing = next((p for p in self.folder_presets if p.custom and p.folders == preset.folders), None)
            try:
                if existing is None:
                    lay = layouts.parse_layout("personal", {"folders": preset.folders, "library": preset.library})
                    existing = folder_presets.add_custom(f"{name} (가져옴)", lay, "프리셋 파일에서 가져온 폴더 구조")
                    self._load_folder_presets()
                idx = self.cb_fpreset.findData(existing.key)
            except cfg.ConfigError as e:
                self.append_log(f"프리셋의 폴더 구조를 쓸 수 없어 지금 구조를 유지해요: {e}")
                return
        if idx >= 0:
            self.cb_fpreset.setCurrentIndex(idx)
            app_settings.save(folder_preset=self.cb_fpreset.currentData())

    # ----------------------------------------------------------------- env
    def _start_env_probe(self) -> None:
        w = EnvWorker()
        w.signals.done.connect(self._on_env)
        self.pool.start(w)

    def _on_env(self, env: EnvInfo) -> None:
        self.env = env
        self.lbl_env.setText(self.env_text().replace(" (수동 설치 안내로 전환)", ""))
        self.lbl_env.setToolTip(self.env_text())
        self.append_log(self.env_text())

    def env_text(self) -> str:
        if self.env is None:
            return "환경 확인 중…"
        wg = f"winget {self.env.winget_version}" if self.env.winget_version else "winget 없음 (수동 설치 안내로 전환)"
        adm = {True: "관리자 그룹: 예", False: "관리자 그룹: 아니요", None: "관리자 그룹: 확인 불가"}[self.env.is_admin_member]
        from ..core.elevation import is_elevated
        if is_elevated():
            adm += " · 관리자 권한으로 실행 중"
        return f"{wg} · {adm}"

    # ------------------------------------------------ folders/library/app
    def _on_scope(self) -> None:
        self.btn_run.setText({"both": "설치 시작", "folders": "폴더 만들기", "programs": "프로그램 설치"}[self.cb_scope.currentData()])

    def _open_layout_editor(self) -> None:
        if self.running:
            return
        dlg = FolderLayoutDialog(layouts.load_active_dict(), self)
        dlg.exec()
        if dlg.saved:
            self.modes = layouts.load_active()
            self.cb_fpreset.setCurrentIndex(0)  # 편집한 구조를 바로 사용
            app_settings.save(folder_preset=folder_presets.MINE)
            self.append_log("폴더 구조 설정을 저장했습니다 (디스크의 기존 폴더는 그대로)")
            self.refresh_preview()

    def _choose_library(self) -> None:
        cur = app_settings.library_path()
        d = QFileDialog.getExistingDirectory(self, "기존 누적 Library 폴더 선택 (취소하면 지정 해제 여부를 묻습니다)",
                                             str(cur or Path.home()))
        if d:
            app_settings.save(library_path=d)
            self.append_log(f"Library 경로 지정: {d}")
        elif cur and QMessageBox.question(self, "Library 경로", f"저장된 Library 경로를 지울까요?\n{cur}\n"
                                          "(폴더 자체는 그대로 남습니다)") == QMessageBox.Yes:
            app_settings.save(library_path=None)
            self.append_log("Library 경로 지정 해제")
        self.refresh_preview()

    def _archive_app(self) -> None:
        if self.running:
            return
        t = self.target()
        if t is None:
            QMessageBox.warning(self, "대상 없음", "작업 드라이브 또는 테스트 경로를 선택하세요.")
            return
        plan = build_archive_plan(t)
        dlg = PlanDialog(plan, Plan("프로그램 설치 없음"), self.mode, True, "", self, ok_text="보관 시작")
        if dlg.exec():
            self.run_plan(plan, Plan("프로그램 설치 없음"))

    # ----------------------------------------------------------------- run
    def _new_context(self) -> InstallContext:
        return InstallContext(mode=self.mode, known=dict(self.detections), env=self.env,
                              install_root=self.install_root())

    def _show_plan(self, confirm: bool, retry_choices=None) -> None:
        if self.running:
            return
        scope = self.cb_scope.currentData()
        if retry_choices is None:
            self.refresh_preview()
            if scope == "programs":
                folder_plan = Plan("폴더 작업 없음 (프로그램 설치만)")
            elif self.plan is None:
                QMessageBox.warning(self, "대상 없음", "작업 드라이브 또는 테스트 경로를 선택하세요.")
                return
            else:
                folder_plan = self.plan
            choices = [] if scope == "folders" else self.selected_programs()
            if scope == "programs" and not choices:
                QMessageBox.information(self, "선택 없음", "설치할 프로그램을 선택하세요.")
                return
        else:
            folder_plan = Plan("재시도: 폴더 작업 없음")
            choices = retry_choices
        ctx = self._new_context()
        install_plan = build_install_plan(choices, ctx)
        if install_plan.items:
            need, free, drive = self.install_space([i.action.program for i in install_plan.items])
            if need:
                msg = f"설치 예상 용량: 약 {cfg.format_size(need)} (대략, 프로젝트·모델 등 추가 데이터 제외)"
                if free is not None:
                    msg += f" · {drive} 남은 공간 {cfg.format_size(free)}"
                    if need > free * 0.9:
                        msg = "<b style='color:#dc2626'>공간이 부족할 수 있어요</b> · " + msg
                install_plan.notes.append(msg)
        if ctx.install_root and install_plan.items:
            install_plan.notes.append(f"프로그램 설치 위치: {ctx.install_root}\\<프로그램 이름> "
                                      "(지원하는 프로그램만, 나머지는 기본 위치)")
        if confirm and self._offer_elevation(install_plan):
            return
        dlg = PlanDialog(folder_plan, install_plan, self.mode, confirm, self.env_text(), self)
        if confirm:
            if dlg.exec():
                self.run_plan(folder_plan, install_plan)
        else:
            dlg.exec()

    def install_space(self, progs) -> tuple[int, int | None, str]:
        """(설치 예정 대략 용량 MB, 설치 드라이브 남은 공간 MB, 드라이브 이름). 이미 설치된 것은 빼고 계산."""
        import shutil
        need = sum(p.approx_size_mb or 0 for p in progs
                   if not ((d := self.detections.get(p.key)) and d.installed))
        root = self.install_root() or os.environ.get("SystemDrive", "C:") + "\\"
        drive = root[:2] if len(root) >= 2 and root[1] == ":" else root
        try:
            free = shutil.disk_usage(root if Path(root).exists() else drive + "\\").free // 1_000_000
        except OSError:
            free = None
        return need, free, drive

    def _offer_elevation(self, install_plan: Plan) -> bool:
        """설치할 프로그램이 2개 이상이고 관리자 권한이 아니면, 관리자 권한으로 다시 실행할지 묻는다.
        다시 실행하면 True (이 창은 닫힘). 회사 PC도 표준 UAC 확인 창만 사용한다."""
        from ..core import elevation
        n = install_plan.count(Check.TODO)
        if n < 2 or elevation.is_elevated() is not False or getattr(self, "_headless", False):
            return False
        if self.env and self.env.is_admin_member is False:
            return False  # 관리자 계정이 아니면 다시 실행해도 소용없음
        box = QMessageBox(self)
        box.setWindowTitle("한 번에 설치하기")
        box.setText(f"프로그램 {n}개를 설치합니다.\n\n지금처럼 실행하면 프로그램마다 Windows 권한 확인 창이 뜰 수 있어요.\n"
                    "관리자 권한으로 다시 실행하면 처음 한 번만 '예'를 누르면 되고, 선택한 내용은 그대로 이어집니다.")
        again = box.addButton("관리자 권한으로 다시 실행", QMessageBox.AcceptRole)
        box.addButton("그냥 진행", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not again:
            return False
        resume = paths.user_data_dir() / "_resume_selection.json"
        try:
            resume.unlink(missing_ok=True)
            save_preset(self.current_preset(), resume)
        except OSError:
            resume = None
        if elevation.relaunch_as_admin(resume):
            self.append_log("관리자 권한으로 다시 실행합니다")
            QApplication.instance().quit()
            return True
        self.append_log("관리자 권한 실행이 취소되어 그대로 진행합니다")
        return False

    def resume_selection(self, path: Path) -> None:
        """관리자 권한으로 다시 실행한 뒤 이전 선택 복원."""
        try:
            self.apply_preset(load_preset(path))
            self.append_log("관리자 권한으로 실행됨 · 이전 선택을 이어서 불러왔어요")
        except (cfg.ConfigError, OSError) as e:
            self.append_log(f"이전 선택을 불러오지 못했어요: {e}")
        finally:
            try:
                path.unlink()
            except OSError:
                pass

    # ----------------------------------------------------------- 중단된 설치 이어하기
    @staticmethod
    def pending_path() -> Path:
        return paths.user_data_dir() / "_pending_install.json"

    def _save_pending(self, install_plan: Plan) -> None:
        """설치 시작 시 선택을 저장해 둔다. 정상적으로 끝나면 지우고, 앱이 중간에 꺼지면 다음 실행 때 이어서 할 수 있다."""
        if not any(i.check is Check.TODO for i in install_plan.items):
            return
        p = self.pending_path()
        try:
            p.unlink(missing_ok=True)
            save_preset(self.current_preset(), p)
        except OSError as e:
            self.append_log(f"이어하기 정보를 저장하지 못했어요: {e}")

    def _clear_pending(self) -> None:
        try:
            self.pending_path().unlink(missing_ok=True)
        except OSError:
            pass

    def offer_pending_resume(self, ask=None) -> bool:
        """지난 설치가 끝나지 않았으면 그때 선택을 불러올지 묻는다. 불러왔으면 True."""
        p = self.pending_path()
        if not p.is_file():
            return False
        try:
            preset = load_preset(p)
        except (cfg.ConfigError, OSError):
            self._clear_pending()
            return False
        n = sum(1 for c in preset.programs.values() if c.selected)
        when = preset.saved_at.replace("T", " ")[:16]
        if ask is None:
            if getattr(self, "_headless", False):
                return False
            ask = lambda: QMessageBox.question(  # noqa: E731
                self, "설치 이어하기",
                f"지난번 설치({when}, 프로그램 {n}개 선택)가 끝까지 진행되지 않았어요.\n\n"
                "그때 선택을 다시 불러올까요? 이미 설치된 것은 건너뛰고 남은 것만 설치돼요.\n"
                "(불러온 뒤 '설치 시작'을 누르면 이어서 진행해요)") == QMessageBox.Yes
        ok = ask()
        if ok:
            self.apply_preset(preset)
            self.append_log(f"지난번 설치 선택을 불러왔어요 ({when}). '설치 시작'을 누르면 남은 것만 설치해요")
        self._clear_pending()
        return bool(ok)

    def run_plan(self, folder_plan: Plan | None = None, install_plan: Plan | None = None) -> None:
        folder_plan = folder_plan if folder_plan is not None else self.plan
        if install_plan is None:
            install_plan = build_install_plan(self.selected_programs(), self._new_context())
        if folder_plan is None:
            return
        combined = Plan(f"{folder_plan.title} + {install_plan.title}", folder_plan.items + install_plan.items)
        self._last_folder_plan, self._last_install_plan = folder_plan, install_plan
        t = self.target()
        self.running = True
        self.btn_run.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.logger = RunLogger("setup")
        self.logger.info(f"{APP_NAME} {__version__} 실행: 대상={t.year_root if t else '-'} 모드={self.mode}"
                         + (" (테스트 경로)" if self.chk_test.isChecked() else "") + f" / {self.env_text()}")
        self.progress.setMaximum(max(len(combined.items), 1))
        self.progress.setValue(0)
        self._run_counts = Counter()
        self._combined = combined
        self._run_started = time.monotonic()
        self._run_text = (f"진행 중 0 / {len(combined.items)}", self._next_label(0))
        self._tick.start()
        self._save_pending(install_plan)
        self._prepare_live_list(combined)
        self._update_status()
        self.executor = Executor(self.logger)
        w = ExecWorker(combined, self.executor)
        w.signals.progress.connect(self._on_exec_progress)
        w.signals.done.connect(self._on_exec_done)
        self.pool.start(w)

    def _stop(self) -> None:
        if self.executor:
            self.executor.cancel()
            self.append_log("중지 요청: 현재 작업이 끝나면 멈춥니다")
            self.btn_stop.setEnabled(False)

    def _on_exec_progress(self, i: int, total: int, item) -> None:
        self.progress.setValue(i)
        r = item.result
        if item.action.category == "program" and r:
            key = item.action.program.key
            it = self.items_by_key.get(key)
            if it is not None:
                mark = {Status.SUCCESS: "✔ ", Status.FAILED: "✖ ", Status.ALREADY_EXISTS: "✔ "}.get(r.status, "")
                if getattr(self, "_progress_dlg", None) is not None:
                    self._progress_dlg.set_done(key, result_row(item), time.monotonic())
                it.setText(COL_STATUS, mark + RESULT_LABEL.get(r.status, r.status.value))
                it.setForeground(COL_STATUS, QBrush(QColor(RESULT_COLOR.get(r.status, "#888"))))
                if r.details.get("path"):
                    it.setText(COL_PATH, r.details["path"])
            if r.status in (Status.ALREADY_EXISTS, Status.SUCCESS, Status.NEEDS_SETUP) and r.details.get("version"):
                self.detections[key] = Detection(True, r.details.get("version", ""), r.details.get("path", ""), "install")
            self.lbl_result.setText(f"{i} / {total} · {item.action.program.name}: {RESULT_LABEL.get(r.status)}")
            self._run_counts[r.status] += 1
            self._run_text = (f"진행 중 {i} / {total}", self._next_label(i))
            self.append_log(f"{RESULT_LABEL.get(r.status)}: {item.action.program.name} {r.message}")
        else:
            self._run_text = (f"진행 중 {i} / {total}", self._next_label(i))
            if r and r.status in (Status.SUCCESS, Status.FAILED):
                self.append_log(f"{STATUS_LABEL[r.status]}: {item.action.describe()} {r.message}")
        self._mark_running(i)
        self._update_status()

    def _prepare_live_list(self, plan: Plan) -> None:
        """설치 시작 시 설치 창(새로 설치할 프로그램만, 하나씩 진행 표시)을 띄우고 목록에도 대기 중을 표시한다."""
        prog_items = [i for i in plan.items if i.action.category == "program"]
        todo = [i for i in prog_items if i.check is Check.TODO]
        self._progress_dlg = None
        if not prog_items:
            return
        for i in todo:
            it = self.items_by_key.get(i.action.program.key)
            if it is not None:
                it.setText(COL_STATUS, "대기 중")
                it.setForeground(COL_STATUS, QBrush(QColor("#8a8f98")))
        rows = [result_row(i) for i in todo]
        skipped = [result_row(i) for i in prog_items if i.check is not Check.TODO]
        for r in skipped:
            d = self.detections.get(r["key"])
            r.update(status=Status.ALREADY_EXISTS.value, version=d.version if d else "", path=d.path if d else "")
        dlg = InstallDialog(rows, skipped, on_stop=self._stop, launcher=self.launch_program, parent=self,
                            guide_opener=self.show_guide, guide_count=self.guide_steps)
        self._progress_dlg = dlg
        winget_mod.progress_hook = self._progress_bridge.progress.emit
        if todo and not getattr(self, "_headless", False):
            dlg.show()
        self._mark_running(0)

    def _effective_library_path(self) -> Path | None:
        """저장된 누적 Library 경로. 테스트 폴더 안의 경로는 실제 생성 위치에서는 쓰지 않는다."""
        if self.mode != "personal":
            return None
        lib = app_settings.library_path()
        if lib and not self.chk_test.isChecked():
            test = self.ed_test.text().strip()
            if (test and _is_under(lib, Path(test))) or "PCSetupTest" in Path(lib).parts:
                return None
        return lib

    def _show_progress_dialog(self) -> None:
        """'진행 상태' 카드 클릭: 이번 설치 창, 없으면 지난 설치 결과."""
        dlg = getattr(self, "_progress_dlg", None)
        if dlg is None:
            self.show_last_result()
            return
        if not getattr(self, "_headless", False):
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()

    @staticmethod
    def last_result_path() -> Path:
        return paths.user_data_dir() / "last_install.json"

    def _save_last_result(self, dlg: "InstallDialog", finished_at: str) -> None:
        import json
        try:
            self.last_result_path().write_text(json.dumps({"finished_at": finished_at, "rows": dlg.rows},
                                                          ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as e:
            self.append_log(f"설치 결과를 저장하지 못했어요: {e}")

    def _no_result_yet(self) -> None:
        """결과 창 기록이 없을 때: 예전 설치 기록(INSTALL_LIST.md, 로그)을 열 수 있게 한다."""
        t = self.target()
        md = t.year_root / "00_PC_Setup" / "INSTALL_LIST.md" if t else None
        box = QMessageBox(self)
        box.setWindowTitle("지난 설치 결과")
        box.setText("이 창에 다시 볼 수 있는 결과는 v0.3.40 이후 설치부터 저장돼요.\n"
                    "그 전 설치 기록은 INSTALL_LIST.md와 실행 로그에 있어요.")
        b_md = box.addButton("설치 기록 열기 (INSTALL_LIST.md)", QMessageBox.ActionRole) if md and md.is_file() else None
        b_log = box.addButton("로그 폴더 열기", QMessageBox.ActionRole)
        box.addButton("닫기", QMessageBox.RejectRole)
        box.exec()
        if b_md is not None and box.clickedButton() is b_md:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(md)))
        elif box.clickedButton() is b_log:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.app_log_dir())))

    def show_last_result(self) -> "InstallDialog | None":
        import json
        dlg = getattr(self, "_progress_dlg", None)
        if dlg is None:
            try:
                d = json.loads(self.last_result_path().read_text(encoding="utf-8"))
                dlg = InstallDialog(d["rows"], launcher=self.launch_program, parent=self,
                                    guide_opener=self.show_guide, guide_count=self.guide_steps,
                                    finished_at=d.get("finished_at", ""))
            except (OSError, ValueError, KeyError):
                if not getattr(self, "_headless", False):
                    self._no_result_yet()
                return None
            self._progress_dlg = dlg
        if not getattr(self, "_headless", False):
            dlg.show()
            dlg.raise_()
        return dlg

    def _mark_running(self, i: int) -> None:
        items = self._combined.items if getattr(self, "_combined", None) else []
        if i >= len(items) or items[i].action.category != "program":
            return
        key = items[i].action.program.key
        if getattr(self, "_progress_dlg", None) is not None and self.running:
            self._progress_dlg.set_running(key, time.monotonic())
        it = self.items_by_key.get(key)
        if it is not None:
            it.setText(COL_STATUS, "▶ 설치 중…")
            it.setForeground(COL_STATUS, QBrush(QColor("#2f7de1")))
            self.tree_prog.scrollToItem(it)

    def _next_label(self, i: int) -> str:
        items = self._combined.items if getattr(self, "_combined", None) else []
        if i >= len(items):
            return "마무리 중"
        a = items[i].action
        return f"설치 중: {a.program.name}" if a.category == "program" else "폴더 만드는 중"

    def _on_tick(self) -> None:
        if not self.running:
            self._tick.stop()
            return
        sec = int(time.monotonic() - self._run_started)
        head, sub = self._run_text
        sub = sub.split("  ·  경과")[0]
        self._run_text = (head, f"{sub}  ·  경과 {sec // 60}분 {sec % 60:02d}초")
        self._update_status()

    # ----------------------------------------------------------- 앱 업데이트
    def check_update_now(self) -> None:
        from ..core import updater
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            info, err = updater.check(), ""
        except Exception as e:  # noqa: BLE001
            info, err = None, str(e)
        finally:
            QApplication.restoreOverrideCursor()
        self._on_update_checked(info, err, quiet=False)

    def _on_update_checked(self, info, err: str, quiet: bool) -> None:
        if info is None:
            self.append_log(f"업데이트 확인 실패: {err}")
            if not quiet and not getattr(self, "_headless", False):
                QMessageBox.warning(self, "업데이트 확인", f"새 버전을 확인하지 못했어요.\n인터넷 연결을 확인해 주세요.\n\n{err}")
            return
        self._update_info = info
        if info.newer:
            self.btn_update.setText(f"새 버전 v{info.version} 업데이트")
            self.btn_update.show()
            self.append_log(f"새 버전 있음: v{info.version} (지금 v{__version__})")
            if not quiet:
                self._offer_update(info)
        else:
            self.btn_update.hide()
            if not quiet and not getattr(self, "_headless", False):
                QMessageBox.information(self, "업데이트 확인", f"지금 최신 버전이에요 (v{__version__}).")

    def _offer_update(self, info) -> None:
        from ..core import updater
        if info is None or getattr(self, "_headless", False):
            return
        if self.running:
            QMessageBox.information(self, "업데이트", "설치가 끝난 뒤에 업데이트할 수 있어요.")
            return
        root = paths.portable_root()
        if info.needs_full_download or root is None:
            why = ("이번 버전은 실행 환경(Python/Qt)이 바뀌어서 전체 zip을 새로 받아야 해요."
                   if info.needs_full_download else "앱 안 업데이트는 휴대용 폴더 버전에서만 돼요.")
            if QMessageBox.question(self, "업데이트", f"새 버전 v{info.version}이 있어요.\n{why}\n\n다운로드 페이지를 열까요?") \
                    == QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(updater.RELEASES_URL))
            return
        changes = updater.fetch_changes()
        box = QMessageBox(self)
        box.setWindowTitle("업데이트")
        box.setText(f"v{__version__} → v{info.version} 으로 업데이트할까요?\n\n"
                    "앱 코드만 바뀌고, 내 설정·프리셋·프로그램 목록은 그대로예요.\n"
                    f"지금 버전은 {root / 'backup'} 폴더에 보관돼요. 끝나면 앱이 다시 시작돼요.")
        if changes:
            box.setDetailedText(changes)
        ok = box.addButton("업데이트", QMessageBox.AcceptRole)
        box.addButton("나중에", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not ok:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            data = updater._get(updater.ARCHIVE_URL, updater.MAX_ARCHIVE, timeout=60)
            backup = updater.apply(data, root / "app", info.version)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            self.append_log(f"업데이트 실패: {e}")
            QMessageBox.warning(self, "업데이트", f"업데이트하지 못했어요. 지금 버전은 그대로예요.\n\n{e}")
            return
        QApplication.restoreOverrideCursor()
        self.append_log(f"v{info.version} 업데이트 완료 (이전 버전 보관: {backup})")
        QMessageBox.information(self, "업데이트", f"v{info.version}으로 업데이트했어요. 앱을 다시 시작합니다.")
        import subprocess
        subprocess.Popen([str(root / "PC_Setup.exe")], cwd=str(root))  # noqa: S603 - 휴대용 폴더의 자기 실행 파일
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 이름
        if self.running:
            if not getattr(self, "_headless", False):
                QMessageBox.information(self, "설치 중", "설치가 진행 중이라 지금은 닫을 수 없어요.\n"
                                        "'중지'를 누르면 지금 설치 중인 프로그램이 끝난 뒤 멈추고, 그다음 닫을 수 있어요.")
            event.ignore()
            return
        super().closeEvent(event)

    def _on_exec_done(self, summary: Counter) -> None:
        self._tick.stop()
        self._clear_pending()
        winget_mod.progress_hook = None
        self.running = False
        self.btn_run.setEnabled(True)
        self.btn_stop.setEnabled(False)
        fp, ip = self._last_folder_plan, self._last_install_plan
        f_ok = sum(1 for i in fp.items if i.result and i.result.status is Status.SUCCESS)
        f_skip = sum(1 for i in fp.items if i.result and i.result.status is Status.ALREADY_EXISTS)
        f_fail = sum(1 for i in fp.items if i.result and i.result.status is Status.FAILED)
        folder_summary = f"생성 {f_ok} · 건너뜀 {f_skip} · 실패 {f_fail}"
        prog = Counter(i.result.status for i in ip.items if i.result)
        text = (f"완료 — 폴더 {folder_summary} / 프로그램 성공 {prog[Status.SUCCESS]} · 실패 {prog[Status.FAILED]}"
                f" · 기존 설치됨 {prog[Status.ALREADY_EXISTS]} · 수동 설치 필요 {prog[Status.MANUAL_REQUIRED]}"
                f" · 추가 설정 필요 {prog[Status.NEEDS_SETUP]}")
        self.lbl_result.setText(text)
        self.logger.info(text)
        need = prog[Status.MANUAL_REQUIRED] + prog[Status.NEEDS_SETUP]
        self._run_text = ("완료" if not prog[Status.FAILED] else f"완료 (실패 {prog[Status.FAILED]})",
                          f"폴더 {folder_summary}" + (f" · 직접 할 일 {need}개" if need else ""))
        self._update_status()
        lib_target = fp.meta.get("library_target")
        if lib_target and Path(lib_target).is_dir() and not self.chk_test.isChecked():  # 테스트 폴더는 저장 안 함
            app_settings.save(library_path=str(lib_target))
            self.append_log(f"누적 Library 경로 저장 (다음 연도부터 재사용): {lib_target}")
        t = self.target()
        if t and (t.year_root / "00_PC_Setup").is_dir():
            append_install_report(t.year_root / "00_PC_Setup" / "INSTALL_LIST.md", ip, self.current_layout()[0].display_name)
        if t:
            self._write_environment(t, quiet=True)
        copied = self.logger.copy_to(t.year_root / "00_PC_Setup" / "Logs") if t else None
        if fp.items and not ip.items and not getattr(self, "_headless", False):
            QMessageBox.information(self, "완료", f"{fp.title}\n{folder_summary}")
        self.append_log(text)
        self.append_log(f"로그: {copied or self.logger.text_path}")
        self.refresh_preview()
        if ip.items:
            self._show_results(fp, ip, folder_summary)
            if not getattr(self, "_headless", False):
                self.start_detection()  # 새로 설치한 프로그램의 최신 여부까지 다시 확인

    def _write_environment(self, t: FolderTarget, quiet: bool = False) -> tuple[bool, str]:
        """00_PC_Setup/ENVIRONMENT.json 갱신 (AI 도구가 읽는 환경 요약)."""
        setup = t.year_root / "00_PC_Setup"
        if not setup.is_dir():
            return False, f"{setup} 폴더가 없어 환경 요약을 만들지 않았습니다 (먼저 폴더를 만드세요)"
        layout = self.current_layout()[0]
        lib = app_settings.library_path() if self.mode == "personal" else None
        data = ai_context.build_environment(
            mode=self.mode, mode_name=layout.display_name, root=t.year_root, folders=list(layout.folders),
            library_path=str(lib) if lib else None,
            programs=ai_context.program_entries(self.catalog, self.detections, self.mode),
            winget_version=self.env.winget_version if self.env else None,
            is_admin_member=self.env.is_admin_member if self.env else None)
        try:
            ok, msg = ai_context.write_environment(setup, data)
        except OSError as e:
            ok, msg = False, f"환경 요약 저장 실패: {e}"
        self.append_log(msg)
        if getattr(self, "logger", None):
            self.logger.info(msg)
        return ok, msg

    def about_text(self) -> str:
        return (f"<h3>{APP_NAME} {__version__}</h3>"
                "<p>개인·회사 PC의 폴더 구조와 프로그램 설치를 한 번에 세팅하는 도구입니다.</p>"
                "<p>만든 사람: minzyyoon · <b>라이선스</b>: MIT (자유롭게 사용·수정·재배포 가능, 저작권 표시 유지)</p>"
                "<p><b>함께 들어 있는 구성 요소</b><br>"
                "· Qt for Python (PySide6) — LGPL-3.0, 수정 없이 사용, 소스: code.qt.io<br>"
                "· Python 3.13 — PSF License</p>"
                "<p>이 앱은 설치 파일을 재배포하지 않고 각 제작사의 공식 배포처(winget)나 공식 다운로드 페이지를 사용합니다. "
                "프로그램 이름과 상표는 각 소유자의 것이며, 유료 프로그램의 라이선스 준수는 사용자 책임입니다.</p>"
                "<p>이 소프트웨어는 \"있는 그대로\" 제공되며 사용으로 생긴 문제에 대해 작성자는 책임지지 않습니다.</p>")

    def _show_about(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("정보 / 라이선스")
        box.setTextFormat(Qt.RichText)
        box.setText(self.about_text())
        lic = paths.resource_dir("licenses")
        btn = box.addButton("라이선스 전문 폴더 열기", QMessageBox.ActionRole) if lic.is_dir() else None
        box.addButton(QMessageBox.Close)
        box.exec()
        if btn is not None and box.clickedButton() is btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(lic.parent if (lic.parent / "THIRD_PARTY_NOTICES.md").is_file() else lic)))

    def _refresh_environment(self) -> None:
        t = self.target()
        if t is None:
            msg = "폴더 생성 위치를 먼저 선택하세요"
        else:
            if not self.detections:
                self.append_log("설치 상태 검사를 하지 않아 프로그램 목록은 비어 있을 수 있습니다")
            msg = self._write_environment(t)[1]
        if not getattr(self, "_headless", False):
            QMessageBox.information(self, "환경 요약", msg)

    def _show_results(self, fp: Plan, ip: Plan, folder_summary: str) -> None:
        """설치 창을 결과 화면으로 바꾸고(같은 창), 결과를 저장해 나중에 다시 볼 수 있게 한다."""
        dlg = getattr(self, "_progress_dlg", None)
        prog = [i for i in ip.items if i.result]
        if dlg is None:
            dlg = InstallDialog([], launcher=self.launch_program, parent=self,
                            guide_opener=self.show_guide, guide_count=self.guide_steps)
            self._progress_dlg = dlg
        done_keys = {r["key"] for r in dlg.rows}
        dlg.skipped = [result_row(i) for i in prog if i.action.program.key not in done_keys]

        def retry():
            failed = [(i.action.program, i.action.version_key) for i in ip.items
                      if i.result and i.result.status in (Status.FAILED, Status.CANCELLED)]
            dlg.hide()
            self._show_plan(confirm=True, retry_choices=failed)

        dlg.set_retry(retry)
        when = datetime.now().strftime("%Y-%m-%d %H:%M")
        dlg.finish(finished_at=when)
        self._save_last_result(dlg, when)
        if not getattr(self, "_headless", False):
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
