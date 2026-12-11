"""winget에서 찾기: 이름으로 공식 winget 소스를 검색(조회만)하고 하나를 고른다."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..core.winget import SearchHit, WingetClient


class WingetSearchDialog(QDialog):
    def __init__(self, winget: WingetClient, query: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("winget에서 찾기")
        self.resize(680, 440)
        self.winget = winget
        self.hits: list[SearchHit] = []
        self.selected: SearchHit | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("프로그램 이름으로 winget 공식 목록을 검색합니다. 설치는 하지 않습니다."))
        row = QHBoxLayout()
        self.ed = QLineEdit(query)
        self.ed.setPlaceholderText("예: krita, discord, blender")
        self.ed.returnPressed.connect(self.search)
        row.addWidget(self.ed, 1)
        b = QPushButton("검색")
        b.clicked.connect(self.search)
        row.addWidget(b)
        lay.addLayout(row)
        self.tbl = QTableWidget(0, 3)
        self.tbl.setHorizontalHeaderLabels(["이름", "winget ID", "버전"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl.setSelectionMode(QTableWidget.SingleSelection)
        self.tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.cellDoubleClicked.connect(lambda *_: self.accept())
        lay.addWidget(self.tbl, 1)
        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        bb = QDialogButtonBox()
        self.btn_ok = bb.addButton("이 프로그램 사용", QDialogButtonBox.AcceptRole)
        bb.addButton("취소", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def search(self) -> None:
        if not self.winget.version():
            self.lbl.setText("이 PC에서 winget을 사용할 수 없어 검색할 수 없습니다. "
                             "winget ID를 알면 직접 입력하거나, '직접 설치'로 공식 URL을 넣어 주세요.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.hits, err = self.winget.search(self.ed.text())
        finally:
            QApplication.restoreOverrideCursor()
        self.tbl.setRowCount(len(self.hits))
        for r, h in enumerate(self.hits):
            for c, v in enumerate((h.name, h.id, h.version)):
                self.tbl.setItem(r, c, QTableWidgetItem(v))
        if err:
            self.lbl.setText(f"검색 실패: {err}")
        elif not self.hits:
            self.lbl.setText("결과가 없습니다. 다른 이름(영문)으로 검색하거나 '직접 설치'로 등록하세요.")
        else:
            self.lbl.setText(f"{len(self.hits)}개 찾음. 게시자(ID 앞부분)가 공식 회사인지 확인하고 고르세요.")
            self.tbl.selectRow(0)

    def accept(self) -> None:
        rows = self.tbl.selectionModel().selectedRows() if self.tbl.selectionModel() else []
        if not rows:
            self.lbl.setText("목록에서 하나를 고르세요.")
            return
        self.selected = self.hits[rows[0].row()]
        super().accept()
