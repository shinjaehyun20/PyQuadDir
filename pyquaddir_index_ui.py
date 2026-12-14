"""Search registered project folders in the existing details tab."""
from datetime import datetime
import os
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                             QMenu, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout)

from pyquaddir_index import build, lookup, projects, remove
from pyquaddir_review import theme
from pyquaddir_search import Results
from pyquaddir_shared import display_path


def open_quick(win):
    work = getattr(win, "file_work", None)
    if not work:
        win.show_status_message("파일 작업 설정을 먼저 확인하세요.")
        return
    pane = win.active_pane()
    tabs = pane.tab_widget
    current = tabs.currentWidget()
    if isinstance(current, QuickResults):
        current.query.setFocus()
        current.query.selectAll()
        return
    root = os.path.abspath(current.current_path)
    page = QuickResults(work, pane, root)
    tabs.setCurrentIndex(tabs.addTab(page, "빠른 검색"))
    page.query.setFocus()


def confirm(parent, root, content):
    dialog = QDialog(parent)
    dialog.setWindowTitle("빠른 검색 폴더 등록")
    dialog.setStyleSheet(theme(parent.win))
    dialog.resize(510, 295)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)

    def paragraph(text):
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setText(text)
        label.setWordWrap(True)
        layout.addWidget(label)
    paragraph("이 폴더와 하위 폴더의 파일 이름을 색인합니다.\n" + root)
    include = QCheckBox("문서 본문도 검색하기")
    include.setObjectName("IndexContent")
    include.setChecked(content)
    layout.addWidget(include)
    paragraph("PPTX · XLSX · HWPX · DOCX · PDF · TXT · MD · CSV\n"
              "이미지로만 된 문서는 글자를 읽을 수 없습니다. 클라우드 파일을 내려받을 수 있습니다.")
    paragraph("경로와 선택한 본문은 이 PC의 앱 프로필에 암호화 없이 저장됩니다. "
              "‘관리 → 색인 삭제’에서 지울 수 있습니다.")
    footer = QHBoxLayout()
    layout.addLayout(footer)
    footer.addStretch()
    cancel = QPushButton("취소")
    cancel.clicked.connect(dialog.reject)
    cancel.setDefault(True)
    footer.addWidget(cancel)
    accept = QPushButton("색인 만들기")
    accept.setObjectName("Primary")
    accept.clicked.connect(dialog.accept)
    footer.addWidget(accept)
    result = include.isChecked() if dialog.exec() else None
    dialog.deleteLater()
    return result


class QuickResults(Results):
    def __init__(self, work, pane, root):
        super().__init__(work.win, pane, root, work.api["format_size"])
        self.setProperty("workspaceName", "빠른 검색")
        self.db = work.store.path.parent / ".pyquaddir-index.sqlite3"
        self.origin = root
        self.project = None
        self.running = False
        self.setStyleSheet(theme(work.win) + ("""
            QComboBox {background:#142135;color:#f3f6ff;border:1px solid #445c76;
                       border-radius:4px;padding:3px 6px;}
            QComboBox QAbstractItemView {background:#142135;color:#f3f6ff;selection-background-color:#205bc5;}
        """ if work.win.dark_mode else ""))
        self.setObjectName("QuickResults")
        self.progress.setTextFormat(Qt.TextFormat.PlainText)
        folders = QHBoxLayout()
        self.layout().insertLayout(0, folders)
        self.roots = QComboBox()
        self.roots.setAccessibleName("검색할 폴더")
        self.roots.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.roots.currentIndexChanged.connect(self.choose)
        folders.addWidget(self.roots, 1)
        self.refresh = QPushButton("지금 갱신")
        self.refresh.clicked.connect(self.action)
        folders.addWidget(self.refresh)
        self.manage = QPushButton("관리")
        menu = QMenu(self.manage)
        menu.addAction("설정 변경 및 다시 만들기…", self.register)
        menu.addAction("색인 삭제…", self.forget)
        self.manage.setMenu(menu)
        folders.addWidget(self.manage)
        line = QHBoxLayout()
        self.layout().insertLayout(1, line)
        self.query = QLineEdit()
        self.query.setPlaceholderText("검색어를 입력하세요")
        self.query.setClearButtonEnabled(True)
        self.query.setAccessibleName("빠른 검색어")
        self.query.textChanged.connect(self.schedule)
        self.query.returnPressed.connect(self.open_first)
        line.addWidget(self.query, 1)
        self.mode = QComboBox()
        self.mode.setMinimumWidth(self.fontMetrics().horizontalAdvance("본문 누락·제한") + 54)
        self.mode.setAccessibleName("검색할 항목")
        self.mode.currentIndexChanged.connect(self.schedule)
        line.addWidget(self.mode)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setStyleSheet("color:#deebff; background:#142135; padding:5px 8px;"
                                 if work.win.dark_mode else "color:#16304a; background:#eff6ff; padding:5px 8px;")
        self.state.setTextFormat(Qt.TextFormat.PlainText)
        self.layout().insertWidget(2, self.state)
        self.debounce = QTimer(self, singleShot=True, interval=55)
        self.debounce.timeout.connect(self.run)
        self.periodic = QTimer(self, interval=60000)
        self.periodic.timeout.connect(self.auto_refresh)
        self.progress.setText("등록한 폴더를 불러오는 중…")
        self.lock(True)
        self.list_projects(root)

    def list_projects(self, selected):
        db = self.db

        def ready(records):
            self.roots.blockSignals(True)
            self.roots.clear()
            active = 0
            items = {Path(p.root): p for p in records}
            paths = list(dict.fromkeys([Path(self.origin), *items]))
            for i, path in enumerate(paths):
                project = items.get(path)
                root = project.root if project else self.origin
                prefix = "" if project else "미등록  ·  "
                label = display_path(root)
                if path.name and label == root:
                    label = f"{path.name}   ·   {root}"
                self.roots.addItem(prefix + label, project)
                self.roots.setItemData(i, root, Qt.ItemDataRole.ToolTipRole)
                if path == Path(selected):
                    active = i
            self.roots.setCurrentIndex(active)
            self.roots.blockSignals(False)
            self.choose()
        self.win.jobs.start(self, "catalog", lambda stop, emit: projects(db), None, ready, self.error)

    def lock(self, busy):
        self.roots.setEnabled(not busy)
        self.manage.setEnabled(not busy and bool(self.project))
        self.refresh.setEnabled(not busy)
        self.refresh.setText("지금 갱신" if self.project else "폴더 등록…")

    def choose(self):
        self.project = project = self.roots.currentData()
        self.current_path = project.root if project else self.origin
        self.roots.setToolTip(self.current_path)
        self.roots.view().setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.lock(False)
        self.mode.blockSignals(True)
        previous = self.mode.currentData()
        self.mode.clear()
        if project and project.content:
            self.mode.addItem("이름 + 본문", "both")
        self.mode.addItem("파일 이름", "name")
        if project and project.content:
            self.mode.addItem("문서 본문", "body")
            self.mode.addItem("본문 누락·제한", "issues")
            if previous in ("body", "issues", "both"):
                self.mode.setCurrentIndex(self.mode.findData(previous))
        self.mode.blockSignals(False)
        self.describe()
        self.schedule()
        self.periodic.start()
        if project and datetime.now().timestamp() - project.updated > 60:
            self.auto_refresh()

    def describe(self):
        p = self.project
        if not p:
            self.state.setText("‘폴더 등록’으로 이 폴더를 추가하거나 위 목록에서 등록한 폴더를 선택하세요.")
            return
        stamp = datetime.fromtimestamp(p.updated).strftime("%m-%d %H:%M")
        details = f"본문 {p.indexed:,}개 · 누락·제한 {p.skipped:,}개" if p.content else "파일 이름만"
        self.state.setText(f"파일 {p.total:,}개 · {details} · {stamp} 갱신"
                           + (f" · 경로 오류 {p.errors:,}개" if p.errors else ""))

    def action(self):
        if self.win.jobs.is_active(self, "build"):
            self.cancel_search()
        elif self.project:
            self.rebuild(self.project.content, refresh=True, force=True)
        else:
            self.register()

    def register(self):
        content = confirm(self, self.current_path, bool(self.project and self.project.content))
        if content is not None:
            self.rebuild(content, refresh=False)

    def auto_refresh(self):
        if self.project and self.isVisible() and self.roots.isEnabled():
            self.rebuild(self.project.content, refresh=True)

    def rebuild(self, content, refresh, force=False):
        self.lock(True)
        self.refresh.setText("중지")
        self.refresh.setEnabled(True)
        self.state.setText("폴더의 변경 사항을 확인하는 중…")
        db, root = self.db, self.current_path

        def run(stop, emit):
            return build(db, root, content, stop, emit, refresh=refresh, force=force or not refresh)
        self.win.jobs.start(self, "build", run, self.state.setText,
                            lambda project: self.broadcast(project.root), self.error)

    def broadcast(self, root):
        # Reduced layouts unparent the hidden panes. Their open tabs are still live.
        pages = (pane.tab_widget.widget(i) for pane in self.win.panes
                 for i in range(pane.tab_widget.count()))
        for page in pages:
            if not isinstance(page, QuickResults) or page.db != self.db:
                continue
            if page is not self and self.win.jobs.is_active(page, "build"):
                continue
            if Path(page.current_path) == Path(root):
                page.reset_query()
            page.lock(True)
            page.list_projects(page.current_path)

    def error(self, message):
        self.reset_query()
        self.progress.setText("등록한 폴더와 연결 상태를 확인하세요.")
        self.lock(False)
        self.periodic.stop()
        self.state.setText("색인 갱신 실패 · " + message)

    def forget(self):
        db, root = self.db, self.current_path
        box = QMessageBox(self)
        box.setWindowTitle("색인 삭제")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"이 폴더의 검색 색인을 삭제할까요?\n{root}\n\n원본 파일은 유지됩니다.")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        self.lock(True)
        self.reset_query()
        self.win.jobs.start(self, "remove", lambda stop, emit: remove(db, root), None,
                            lambda _: self.broadcast(root), self.error)

    def reset_query(self):
        self.win.jobs.cancel(self, "quick")
        self.debounce.stop()
        self.running = False
        self.model.beginResetModel()
        self.model.columns = (*self.model.columns[:2],
                              "본문 상태" if self.mode.currentData() == "issues" else "유형",
                              *self.model.columns[3:])
        self.model.paths.clear()
        self.model.rows.clear()
        self.model.tips.clear()
        self.model.endResetModel()
        self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 2, 2)

    def schedule(self):
        self.reset_query()
        if not self.project:
            self.progress.setText("등록 전에는 파일을 읽지 않습니다.")
        elif self.query.text().strip() or self.mode.currentData() == "issues":
            self.progress.setText("검색 중…")
            self.debounce.start()
        else:
            self.progress.setText("검색어를 입력하면 결과가 표시됩니다.   ·   Enter로 위치 열기")

    def run(self):
        self.debounce.stop()
        self.running = True
        db, project = self.db, self.project
        term, mode = self.query.text(), self.mode.currentData()

        def batch(items):
            rows = []
            for row, state in items:
                if state:
                    self.model.tips[row[0]] = state
                if mode == "issues":
                    row = (*row[:3], state, *row[4:])
                rows.append(row)
            self.receive((rows, project.total, project.errors, project.root))
        self.win.jobs.start(self, "quick", lambda stop, emit: lookup(db, project, term, mode, stop, emit),
                            batch, self.complete, self.error_query)

    def complete(self, count):
        self.running = False
        self.progress.setText(f"검색 결과 {count:,}개   ·   Enter 위치 열기   ·   Ctrl+Enter 다른 패널")

    def error_query(self, message):
        self.running = False
        self.progress.setText("검색 오류 · " + message)

    def open_first(self):
        if self.view.currentIndex().isValid():
            self.reveal(False)
        elif self.debounce.isActive():
            self.run()

    def cancel_search(self):
        if self.win.jobs.is_active(self, "build"):
            self.win.jobs.cancel(self, "build")
            self.periodic.stop()
            self.lock(False)
            self.state.setText("갱신 중지 · 마지막으로 저장된 색인을 유지합니다.")
        elif self.running or self.debounce.isActive():
            self.reset_query()
            self.progress.setText("검색을 취소했습니다.")
