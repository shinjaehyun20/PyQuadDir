"""Qt preview, explicit selection and confirmation for a pinned delivery folder."""
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                             QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from pyquaddir_delivery import compare, send
from pyquaddir_review import theme
from pyquaddir_shared import display_path
from pyquaddir_work import path_key


class Delivery(QDialog):
    def __init__(self, work, pane, index, path):
        super().__init__(work.win)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.work, self.pane, self.index = work, pane, index
        self.source, self.dest = Path(pane.current_path()), Path(path)
        self.busy = False
        self.rows = []
        self.setWindowTitle("납품 비교·전송")
        self.setStyleSheet(theme(work.win))
        self.resize(980, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        for label, folder in ((f"작업  #{pane.pane_index+1}", self.source),
                              (f"납품  #{index+1}", self.dest)):
            line = QLabel(f"{label}      {display_path(str(folder))}")
            line.setTextFormat(Qt.TextFormat.PlainText)
            line.setWordWrap(True)
            line.setToolTip(str(folder))
            line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(line)
        layout.addWidget(QLabel("현재 폴더의 문서별 최신본만 비교합니다.   ·   PowerPoint, Excel, Word, 한글, PDF   ·   하위 폴더 제외"))
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setHeaderLabels(["비교 결과", "작업 파일", "최근 납품본", "저장할 이름"])
        self.tree.setColumnWidth(0, 145)
        self.tree.header().setStretchLastSection(False)
        for i in range(1, 4):
            self.tree.header().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        self.tree.itemChanged.connect(self.update_count)
        layout.addWidget(self.tree, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.select = QPushButton("전송 가능 전체 선택")
        self.select.clicked.connect(self.toggle)
        self.refresh = QPushButton("다시 비교")
        self.refresh.clicked.connect(self.scan)
        self.submit = QPushButton("선택 복사")
        self.submit.setObjectName("Primary")
        self.submit.clicked.connect(self.confirm)
        self.dismiss = QPushButton("닫기")
        self.dismiss.clicked.connect(self.reject)
        for button in (self.select, self.refresh, self.submit, self.dismiss):
            if button is self.submit:
                buttons.addStretch()
            button.setAutoDefault(False)
            buttons.addWidget(button)
        self.finished.connect(lambda: work.win.jobs.cancel(self))
        self.scan()

    def valid(self):
        target = self.work.win.panes[self.index]
        if not target.current_tab() or path_key(target.current_path()) != path_key(self.dest):
            self.status.setText(f"패널 #{self.index+1}에서 지정한 납품 폴더를 다시 열어 주세요. 다른 폴더로 전송하지 않습니다.")
            return False
        if not self.pane.current_tab() or path_key(self.pane.current_path()) != path_key(self.source):
            self.status.setText("작업 폴더가 바뀌었습니다. 창을 닫고 다시 비교하세요.")
            return False
        return True

    def scan(self):
        self.rows = []
        self.tree.clear()
        self.select.setEnabled(False)
        self.submit.setEnabled(False)
        if not self.valid():
            return
        self.refresh.setEnabled(False)
        self.status.setText("폴더를 확인하는 중…")
        source, dest = self.source, self.dest

        def run(stop, emit):
            def check():
                if stop.is_set():
                    raise CancelledError
            return compare(source, dest, check, emit)
        self.work.win.jobs.start(self, "delivery-preview", run, self.status.setText, self.populate, self.failed)

    def populate(self, result):
        self.folders, self.rows = result
        self.tree.blockSignals(True)
        for row in self.rows:
            item = QTreeWidgetItem(self.tree, [row.status, row.source.name,
                                               row.previous.name if row.previous else "—",
                                               row.output.name if row.output else "—"])
            for col in range(4):
                item.setToolTip(col, item.text(col))
            if row.output:
                item.setCheckState(0, Qt.CheckState.Unchecked)
            else:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        self.tree.blockSignals(False)
        self.refresh.setEnabled(True)
        count = sum(bool(row.output) for row in self.rows)
        self.select.setEnabled(bool(count))
        self.update_count()
        self.status.setText(f"문서 {len(self.rows)}건 중 {count}건 전송 가능   ·   원본과 이전 납품본은 유지됩니다."
                            if self.rows else "비교할 문서가 없습니다. 작업 폴더와 파일 형식을 확인하세요.")

    def selected(self):
        return tuple(r for i, r in enumerate(self.rows) if r.output and
                     self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked)

    def toggle(self):
        select = len(self.selected()) < sum(bool(row.output) for row in self.rows)
        self.tree.blockSignals(True)
        for i, row in enumerate(self.rows):
            if row.output:
                self.tree.topLevelItem(i).setCheckState(0, Qt.CheckState.Checked if select else Qt.CheckState.Unchecked)
        self.tree.blockSignals(False)
        self.update_count()

    def update_count(self):
        count = len(self.selected())
        self.submit.setEnabled(bool(count) and not self.busy)
        self.submit.setText(f"선택한 {count}건 복사")
        self.select.setText("전체 해제" if count and count == sum(bool(r.output) for r in self.rows)
                            else "전송 가능 전체 선택")

    def confirm(self):
        rows = self.selected()
        if not rows or self.busy or not self.valid():
            return
        box = QMessageBox(self)
        box.setWindowTitle("납품 폴더 확인")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"선택한 문서 {len(rows)}건을 복사할까요?\n\n작업  {self.source}\n납품  {self.dest}")
        names = [r.output.name for r in rows]
        box.setInformativeText("\n".join(names[:5]) + (f"\n외 {len(names)-5}건" if len(names) > 5 else "")
                               + "\n\n공유 폴더에서는 다른 사용자에게 파일이 보일 수 있습니다.")
        if len(names) > 5:
            box.setDetailedText("\n".join(names))
        yes = box.addButton("복사", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() != yes or not self.valid():
            return
        self.busy = True
        self.work.writes.add(self)
        for control in (self.submit, self.refresh, self.select, self.tree):
            control.setEnabled(False)
        self.dismiss.setText("중지")
        self.cancel = cancel = Event()
        folders = self.folders
        self.work.win.jobs.start(self, "delivery-send", lambda stop, emit: send(rows, folders, cancel, emit),
                                 self.status.setText, self.completed, self.failed)

    def completed(self, result):
        chosen = {r.key for r in self.selected()}
        self.tree.blockSignals(True)
        for i, row in enumerate(self.rows):
            item = self.tree.topLevelItem(i)
            if row.key in chosen:
                status = result.get(row.key, "중지됨")
                item.setText(0, status)
                item.setToolTip(0, status)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        self.tree.blockSignals(False)
        done = sum(value == "복사 완료" for value in result.values())
        self.finish(f"복사 완료 {done}건   ·   실패 {len(result)-done}건   ·   중지 {len(chosen)-len(result)}건"
                    "   |   Google Drive 동기화 상태는 Drive에서 확인하세요.")
        self.work.win.refresh_all_panes()

    def finish(self, message):
        self.busy = False
        self.work.writes.discard(self)
        self.rows = []
        self.tree.setEnabled(True)
        self.dismiss.setEnabled(True)
        self.dismiss.setText("닫기")
        self.refresh.setEnabled(True)
        self.submit.setText("선택 복사")
        self.status.setText(message)

    def failed(self, reason):
        self.finish("작업을 마치지 못했습니다. " + reason)

    def reject(self):
        if self.busy:
            self.cancel.set()
            self.dismiss.setEnabled(False)
            self.status.setText("중지 중입니다. 이미 완료한 복사본은 유지됩니다.")
        else:
            super().reject()
