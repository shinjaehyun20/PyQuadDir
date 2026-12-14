"""On-demand search. Only matching paths cross the worker boundary."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
import os
import stat
from time import monotonic

from PyQt6.QtCore import QAbstractListModel, QModelIndex, Qt, QEvent
from PyQt6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                             QLineEdit, QMenu, QTableView, QHeaderView, QVBoxLayout, QWidget)
from pyquaddir_xray_diff import HEAVY_GENERATED_DIRS, is_reparse_or_symlink


DEFAULT_EXCLUDE = ", ".join(sorted(HEAVY_GENERATED_DIRS | {".git"}))


def bounds(options):
    low, high = (int(options.get(k) or 0) for k in ("minimum", "maximum"))
    if min(low, high) < 0 or (high and low > high):
        raise ValueError("파일 크기 범위를 확인하세요.")
    first, last = (options.get(k) for k in ("since", "until"))
    start = datetime.combine(date.fromisoformat(first), time.min).timestamp() if first else None
    end = datetime.combine(date.fromisoformat(last) + timedelta(days=1), time.min).timestamp() if last else None
    if start and end and start >= end:
        raise ValueError("수정일 범위를 확인하세요.")
    return low, high, start, end


def contains(path, needle, read_text, stop):
    text, encoding = read_text(path, max_bytes=1048576)
    if encoding == "오류":
        raise OSError(text)
    if needle in text.casefold():
        return True
    if os.path.getsize(path) <= 1048576:
        return False
    # Incremental decoding preserves characters split across a block boundary.
    codec = encoding.split(" ")[0].lower()
    tail = ""
    with open(path, encoding=codec, errors="replace") as stream:
        while not stop.is_set() and (block := stream.read(131072)):
            value = tail + block.casefold()
            if needle in value:
                return True
            tail = value[-len(needle):]
    return False


def search(root, selected, options, read_text, text_types, stop, emit):
    mode = options.get("scope", 1)
    hidden = options.get("hidden", False)
    term = options.get("name", "").casefold()
    content = options.get("content", "").casefold()
    ext = options.get("extension", "").casefold().lstrip(".")
    excluded = {s.strip().casefold() for s in options.get("exclude", DEFAULT_EXCLUDE).split(",")}
    low, high, first, last = bounds(options)
    scanned = failures = matches = 0
    reason = ""
    batch = []
    tick = monotonic()

    def flush():
        nonlocal batch, tick
        emit((batch, scanned, failures, reason))
        batch = []
        tick = monotonic()

    def visit(path, name, info):
        nonlocal matches, scanned
        scanned += 1
        if info is not None and stat.S_ISDIR(info.st_mode):
            return
        if term not in name.casefold():
            return
        suffix = os.path.splitext(name)[1].casefold()
        if ext and suffix != "." + ext:
            return
        if content and suffix not in text_types:
            return
        if low or high or first or last:
            if ((low and info.st_size < low) or (high and info.st_size > high)
                    or (first and info.st_mtime < first) or (last and info.st_mtime >= last)):
                return
        if content and not contains(path, content, read_text, stop):
            return
        matches += 1
        batch.append(path)
        if matches == 1 or len(batch) >= 256:
            flush()

    def failed(exc):
        nonlocal failures, reason
        failures += 1
        reason = str(exc)

    def walk(folder):
        if stop.is_set() or is_reparse_or_symlink(folder):
            return
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if stop.is_set():
                        return
                    if entry.name.casefold().startswith(".pyquaddir-"):
                        continue
                    if not hidden and entry.name.startswith("."):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if is_reparse_or_symlink(entry):
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            if mode != 0 and entry.name.casefold() not in excluded:
                                walk(entry.path)
                        elif stat.S_ISREG(info.st_mode):
                            visit(entry.path, entry.name, info)
                        if monotonic() - tick > .08:
                            flush()
                    except OSError as exc:
                        failed(exc)
        except (OSError, RecursionError) as exc:
            failed(exc)

    if mode == 2:
        for path in dict.fromkeys(selected):
            if stop.is_set():
                break
            try:
                if any(p.casefold().startswith(".pyquaddir-") for p in Path(path).parts):
                    continue
                if any(is_reparse_or_symlink(p) for p in (Path(path), *Path(path).parents)):
                    continue
                info = os.lstat(path)
                if stat.S_ISDIR(info.st_mode):
                    if Path(path).name.casefold() not in excluded:
                        walk(path)
                elif stat.S_ISREG(info.st_mode):
                    visit(path, os.path.basename(path), info)
            except OSError as exc:
                failed(exc)
    elif not any(p.casefold().startswith(".pyquaddir-") for p in Path(root).parts) and not any(
            is_reparse_or_symlink(p) for p in Path(root).parents):
        walk(root)
    flush()
    return matches


class Paths(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.paths = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.paths)

    def data(self, index, role):
        if index.isValid() and role in (0, 3):
            return self.paths[index.row()]

    def append(self, rows):
        if rows:
            count = len(self.paths)
            self.beginInsertRows(QModelIndex(), count, count + len(rows) - 1)
            self.paths.extend(rows)
            self.endInsertRows()


class Results(QWidget):
    def __init__(self, win, pane, root):
        super().__init__()
        self.win, self.pane, self.current_path = win, pane, root
        self.view_mode = "details"
        self.running = True
        self.setProperty("workspaceName", "검색 결과")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 3, 5, 3)
        self.progress = QLabel("검색 중…")
        self.view = QTableView()
        self.view.setShowGrid(False)
        self.view.setWordWrap(False)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.view.horizontalHeader().hide()
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.model = Paths()
        self.view.setModel(self.model)
        self.view.installEventFilter(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.path_menu)
        self.view.doubleClicked.connect(lambda *_: self.reveal(False))
        layout.addWidget(self.progress)
        layout.addWidget(self.view)
        self.summary = ""

    def selected_file_paths(self):
        rows = sorted({i.row() for i in self.view.selectionModel().selectedIndexes()})
        return [self.model.paths[row] for row in rows]

    def path_menu(self, pos):
        index = self.view.indexAt(pos)
        if not index.isValid():
            return
        if not self.view.selectionModel().isSelected(index):
            self.view.setCurrentIndex(index)
        rows = sorted(i.row() for i in self.view.selectionModel().selectedIndexes())
        paths = [self.model.paths[r] for r in rows] or [self.model.paths[index.row()]]
        menu = QMenu(self)
        text = "경로 복사" if len(paths) == 1 else f"경로 복사 ({len(paths)}개)"
        action = menu.addAction(self.win.command_icon("path", self.win.dark_mode), text)
        action.triggered.connect(lambda: self.win.copy_paths(paths))
        menu.addAction("내용 찾기 및 바꾸기…\tCtrl+H").triggered.connect(lambda: self.win.open_replace(paths))
        if hasattr(self.win, "file_work"):
            self.win.file_work.context(menu, paths)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.view.viewport().mapToGlobal(pos))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.FocusIn:
            self.win._set_active_pane(self.pane.pane_index)
        if event.type() == QEvent.Type.KeyPress and (
            event.key() == Qt.Key.Key_Menu or
            (event.key() == Qt.Key.Key_F10 and event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        ):
            self.path_menu(self.view.visualRect(self.view.currentIndex()).center())
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_F3:
            self.step(-1 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.cancel_search()
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.reveal(bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
            return True
        return False

    def step(self, amount):
        if self.model.paths:
            row = (self.view.currentIndex().row() + amount) % len(self.model.paths)
            self.view.setCurrentIndex(self.model.index(row, 0))

    def reveal(self, other):
        idx = self.view.currentIndex()
        if not idx.isValid():
            return
        path = self.model.paths[idx.row()]
        dest = self.pane
        if other:
            dest = next((p for p in self.win.panes if p is not self.pane and p.isVisible()), None)
            if dest is None:
                self.win.show_status_message("다른 패널을 먼저 표시하세요.")
                return
        self.win._set_active_pane(dest.pane_index)
        tab = dest.add_new_tab(os.path.dirname(path))
        if not tab.select_specific_file(path):
            def check():
                if not tab.selected_file_paths():
                    self.win.show_status_message("파일을 찾을 수 없거나 숨겨져 있습니다.")
            tab._after_load.append(check)
        tab.stack.currentWidget().setFocus()

    def receive(self, message):
        rows, scanned, failed, reason = message
        self.model.append(rows)
        if rows and not self.view.currentIndex().isValid():
            self.view.setCurrentIndex(self.model.index(0, 0))
        self.summary = f"{scanned:,}개 확인 · 결과 {len(self.model.paths):,}개 · 오류 {failed:,}개"
        self.progress.setToolTip(reason or self.current_path)
        self.progress.setText("검색 중 · " + self.summary)
        if self.isVisible():
            self.win.show_status_message(self.progress.text() + " · Esc 취소")

    def finish(self, state):
        self.running = False
        self.progress.setText(state + " · " + self.summary)
        if self.isVisible():
            self.win.show_status_message(self.progress.text() + " · Enter 위치 열기 · Ctrl+Enter 다른 패널")

    def cancel_search(self):
        if self.running:
            self.win.jobs.cancel(self)
            self.finish("검색 취소")


def start(win, pane, root, selected, options, api):
    options = dict(options)
    options.setdefault("hidden", win.show_hidden_files)
    page = Results(win, pane, root)
    index = pane.tab_widget.addTab(page, "검색 결과")
    pane.tab_widget.setCurrentIndex(index)
    page.view.setFocus()
    types = set(api["TEXT_PREVIEW_EXTENSIONS"]) | set(api["HTML_EXTENSIONS"])
    read = api["read_text_file_smart"]
    win.jobs.start(page, "search",
                   lambda stop, emit: search(root, selected, options, read, types, stop, emit),
                   page.receive, lambda _: page.finish("검색 완료"), page.finish)
    return page


def prompt(win, api):
    pane = win.active_pane()
    tab = pane.current_tab()
    root = pane.tab_widget.currentWidget().current_path
    selected = tab.selected_file_paths() if tab else []
    dialog = QDialog(win)
    dialog.setWindowTitle("파일 찾기")
    dialog.setMinimumWidth(min(420, win.width() - 16))
    form = QFormLayout(dialog)
    opts = win.config.get("search_options", {})
    history = win.config.get("search_history", [])
    scope = QComboBox()
    scope.addItems(["이 폴더만", "하위 폴더 포함", "선택한 항목만"])
    scope.setCurrentIndex(opts.get("scope", 1))
    form.addRow("범위", scope)
    fields = {}
    for key, title in [("name", "이름"), ("extension", "확장자"), ("content", "내용"),
                       ("minimum", "최소 크기 (바이트)"), ("maximum", "최대 크기 (바이트)"),
                       ("since", "수정 시작일"), ("until", "수정 종료일"), ("exclude", "제외할 폴더")]:
        if key == "name":
            field = QComboBox()
            field.setEditable(True)
            field.addItems(history)
            field.setEditText(opts.get(key, ""))
            field.lineEdit().selectAll()
        else:
            field = QLineEdit(opts.get(key, DEFAULT_EXCLUDE if key == "exclude" else ""))
            if key in ("since", "until"):
                field.setPlaceholderText("YYYY-MM-DD")
            if key == "exclude":
                field.setPlaceholderText("쉼표로 구분")
        field.setObjectName("search_" + key)
        fields[key] = field
        form.addRow(title, field)
    error = QLabel()
    save_name = QLineEdit()
    if hasattr(win, "file_work"):
        save_name.setObjectName("search_save_name")
        save_name.setPlaceholderText("선택 사항 · 이름을 입력하면 조건을 저장합니다")
        form.addRow("검색 이름", save_name)
    form.addRow(error)
    buttons = QDialogButtonBox()
    buttons.addButton("찾기", QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
    buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
    form.addRow(buttons)
    buttons.rejected.connect(dialog.reject)

    def accept():
        values = {k: (f.currentText() if k == "name" else f.text()).strip() for k, f in fields.items()}
        values["scope"] = scope.currentIndex()
        try:
            bounds(values)
        except (ValueError, OverflowError, OSError):
            error.setText("크기와 날짜의 형식 및 범위를 확인하세요.")
            return
        if values["scope"] == 2 and not selected:
            error.setText("먼저 파일이나 폴더를 선택하세요.")
            return
        name = save_name.text().strip()
        if name:
            try:
                if not win.file_work.save_search(name, root, selected, values):
                    return
            except Exception as exc:
                error.setText(str(exc))
                return
        win.config["search_options"] = values
        term = values["name"] or values["content"] or values["extension"]
        win.config["search_history"] = list(dict.fromkeys(([term] if term else []) + history))[:10]
        dialog.accept()
        start(win, pane, root, selected, values, api)
        win.save_config()

    buttons.accepted.connect(accept)
    fields["name"].setFocus()
    dialog.exec()
