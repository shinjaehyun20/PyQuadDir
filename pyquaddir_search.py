"""On-demand search. Capture file details during the scan without stat calls in the results view."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
import os
import stat
from time import monotonic

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, QEvent, QSize, QSortFilterProxyModel
from PyQt6.QtGui import QIcon, QPixmap
from pyquaddir_shared import display_path
from PyQt6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                             QHBoxLayout, QLineEdit, QMenu, QTableView, QHeaderView, QVBoxLayout, QWidget)
from pyquaddir_xray_diff import HEAVY_GENERATED_DIRS, is_reparse_or_symlink


DEFAULT_EXCLUDE = ", ".join(sorted(HEAVY_GENERATED_DIRS | {".git"}))


def extensions(value):
    return {"." + ext for part in value.split(",") if (ext := part.strip().casefold().lstrip("."))}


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


def details_row(path, size, stamp):
    name = os.path.basename(path)
    suffix = os.path.splitext(name)[1].casefold()
    try:
        modified = datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")
    except (ValueError, OverflowError, OSError):
        modified = "—"
    folder = display_path(os.path.dirname(path))
    kind = suffix[1:].upper() + " 파일" if suffix else "파일"
    return (str(path), name, modified, kind, size, folder, stamp, suffix)


def dedupe_search_roots(paths):
    """존재하는 폴더 목록에서 중복 및 상위/하위 포함 경로를 병합해 반환한다."""
    candidates = []
    seen_real = set()
    for raw in paths or ():
        if not raw:
            continue
        p_str = os.path.abspath(str(raw))
        if not os.path.isdir(p_str):
            continue
        try:
            real_norm = os.path.normcase(os.path.realpath(p_str))
        except OSError:
            continue
        if real_norm in seen_real:
            continue
        seen_real.add(real_norm)
        candidates.append((len(Path(real_norm).parts), real_norm, p_str))
    candidates.sort(key=lambda item: (item[0], item[1]))
    kept = []
    kept_real = []
    for _, real_norm, p_str in candidates:
        nested = False
        for parent_real in kept_real:
            try:
                if os.path.commonpath([parent_real, real_norm]) == parent_real:
                    nested = True
                    break
            except ValueError:
                continue
        if not nested:
            kept.append(p_str)
            kept_real.append(real_norm)
    return kept


def search(root, selected, options, read_text, text_types, stop, emit, *, details=False, indexing=False):
    mode = options.get("scope", 1)
    hidden = options.get("hidden", False)
    term = options.get("name", "").casefold()
    content = options.get("content", "").casefold()
    types = extensions(options.get("extension", ""))
    excluded = {s.strip().casefold() for s in options.get("exclude", DEFAULT_EXCLUDE).split(",")}
    low, high, first, last = bounds(options)
    scanned = failures = matches = 0
    reason = ""
    batch = []
    seen_files = set()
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
        if types and suffix not in types:
            return
        if content and suffix not in text_types:
            return
        if low or high or first or last:
            if ((low and info.st_size < low) or (high and info.st_size > high)
                    or (first and info.st_mtime < first) or (last and info.st_mtime >= last)):
                return
        if content and not contains(path, content, read_text, stop):
            return
        file_key = os.path.normcase(os.path.abspath(str(path)))
        if file_key in seen_files:
            return
        seen_files.add(file_key)
        matches += 1
        if indexing:
            batch.append((str(path), info.st_size, info.st_mtime_ns))
        elif details:
            batch.append(details_row(path, info.st_size, info.st_mtime))
        else:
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
                        if indexing and (entry.name.startswith("~$") or
                                         getattr(info, "st_file_attributes", 0) & 6):
                            continue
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
    elif mode in (3, 4):
        roots = dedupe_search_roots(options.get("roots") or [root])
        for target_root in roots:
            if stop.is_set():
                break
            if any(p.casefold().startswith(".pyquaddir-") for p in Path(target_root).parts):
                continue
            if any(is_reparse_or_symlink(p) for p in Path(target_root).parents):
                continue
            walk(target_root)
    elif not any(p.casefold().startswith(".pyquaddir-") for p in Path(root).parts) and not any(
            is_reparse_or_symlink(p) for p in Path(root).parents):
        walk(root)
    flush()
    return matches


class Paths(QAbstractTableModel):
    columns = ("이름", "수정한 날짜", "유형", "크기", "폴더 위치")
    path_role = Qt.ItemDataRole.UserRole + 1

    def __init__(self, format_size, icons):
        super().__init__()
        self.paths = []
        self.rows = []
        self.tips = {}
        self.format_size = format_size
        self.icons = {} if icons else None

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section]

    def data(self, index, role):
        if not index.isValid():
            return
        path, name, modified, kind, size, folder, stamp, ext = self.rows[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self.format_size(size) if col == 3 else self.rows[index.row()][col+1]
        if role == Qt.ItemDataRole.UserRole:
            if col == 1:
                return stamp
            if col == 3:
                return size
            return self.rows[index.row()][col+1].casefold()
        if role == Qt.ItemDataRole.ToolTipRole and path in self.tips:
            return f"{path}\n본문 색인 · {self.tips[path]}"
        if role in (Qt.ItemDataRole.ToolTipRole, self.path_role):
            return path
        if role == Qt.ItemDataRole.TextAlignmentRole and col == 3:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.DecorationRole and col == 0 and self.icons is not None:
            return self.icons.get(ext)

    def append(self, rows):
        if rows:
            count = len(self.paths)
            self.beginInsertRows(QModelIndex(), count, count + len(rows) - 1)
            self.paths.extend(row[0] for row in rows)
            self.rows.extend(rows)
            self.endInsertRows()


class Results(QWidget):
    def __init__(self, win, pane, root, format_size):
        super().__init__()
        self.win, self.pane, self.current_path = win, pane, root
        self.view_mode = "details"
        self.running = True
        self.setProperty("workspaceName", "검색 결과")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 3, 5, 3)
        self.progress = QLabel("검색 중…")
        self.progress.setStyleSheet("background:#1e293b;color:#f1f5f9;padding:5px 8px;"
                                    if win.dark_mode else "background:#eff6ff;color:#16304a;padding:5px 8px;")
        self.view = QTableView()
        self.view.setShowGrid(False)
        self.view.setWordWrap(False)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.view.setStyleSheet("QTableView::item { padding: 0px 5px; }")
        self.view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.view.setAlternatingRowColors(True)
        self.view.setIconSize(QSize(20, 20))
        self.view.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.model = Paths(format_size, getattr(win, "show_icons", True))
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.view.setModel(self.proxy)
        self.view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.view.setSortingEnabled(True)
        self.view.horizontalHeader().setStretchLastSection(True)
        for col, width in enumerate((280, 152, 100, 90, 270)):
            self.view.setColumnWidth(col, width)
        self.view.verticalHeader().setDefaultSectionSize(32)
        self.pending_icons = set()
        self.view.installEventFilter(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.path_menu)
        self.view.doubleClicked.connect(lambda *_: self.reveal(False))
        layout.addWidget(self.progress)
        layout.addWidget(self.view)
        self.summary = ""

    def selected_file_paths(self):
        rows = sorted(self.view.selectionModel().selectedRows(), key=lambda i: i.row())
        return [i.data(Paths.path_role) for i in rows]

    def path_menu(self, pos):
        index = self.view.indexAt(pos)
        if not index.isValid():
            return
        if not self.view.selectionModel().isSelected(index):
            self.view.setCurrentIndex(index)
        paths = self.selected_file_paths() or [index.data(Paths.path_role)]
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
            self.view.setCurrentIndex(self.proxy.index(row, 0))

    def reveal(self, other):
        idx = self.view.currentIndex()
        if not idx.isValid():
            return
        path = idx.data(Paths.path_role)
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

    def load_icons(self):
        if not self.pending_icons or self.win.jobs.is_active(self, "search-icons"):
            return
        from pyquaddir_jobs import file_type_image, _extension_badge
        extensions = tuple(self.pending_icons)
        self.pending_icons.clear()

        def run(stop, emit):
            for ext in extensions:
                if stop.is_set():
                    break
                emit((ext, file_type_image(ext, stop) or _extension_badge(ext)))

        def apply(pair):
            ext, image = pair
            if image and not image.isNull():
                self.model.icons[ext] = QIcon(QPixmap.fromImage(image))
                self.view.viewport().update()
        self.win.jobs.start(self, "search-icons", run, apply, lambda _: self.load_icons())

    def receive(self, message):
        rows, scanned, failed, reason = message
        if self.model.icons is not None:
            for row in rows:
                ext = row[-1]
                if ext not in self.model.icons and len(self.model.icons) < 256:
                    self.model.icons[ext] = None
                    self.pending_icons.add(ext)
            self.load_icons()
        self.model.append(rows)
        if rows and not self.view.currentIndex().isValid():
            self.view.setCurrentIndex(self.proxy.index(0, 0))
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
    mode = options.get("scope", 1)
    if mode in (3, 4) and not options.get("roots"):
        if mode == 3:
            options["roots"] = dedupe_search_roots(pane.get_all_tab_paths())
        else:
            if hasattr(win, "all_pane_tab_paths"):
                options["roots"] = dedupe_search_roots(win.all_pane_tab_paths(include_dormant=True))
            else:
                panes = [p for p in getattr(win, "panes", (pane,)) if p.isVisible()] or list(
                    getattr(win, "panes", (pane,))
                )
                options["roots"] = dedupe_search_roots([p for pn in panes for p in pn.get_all_tab_paths()])
    page = Results(win, pane, root, api["format_size"])
    index = pane.tab_widget.addTab(page, "검색 결과")
    pane.tab_widget.setCurrentIndex(index)
    page.view.setFocus()
    types = set(api["TEXT_PREVIEW_EXTENSIONS"]) | set(api["HTML_EXTENSIONS"])
    read = api["read_text_file_smart"]
    win.jobs.start(page, "search",
                   lambda stop, emit: search(root, selected, options, read, types, stop, emit, details=True),
                   page.receive, lambda _: page.finish("검색 완료"), page.finish)
    return page


def prompt(win, api):
    pane = win.active_pane()
    tab = pane.tab_widget.currentWidget()
    root = tab.current_path
    selected = tab.selected_file_paths() if hasattr(tab, "selected_file_paths") else []
    dialog = QDialog(win)
    dialog.setWindowTitle("파일 찾기")
    dialog.setObjectName("FileSearch")
    from pyquaddir_review import theme
    dialog.setStyleSheet(theme(win) + ("""
        QComboBox {color:#f3f6ff;background:#142135;border:1px solid #445c76;
                   border-radius:5px;padding:2px 8px;}
        QComboBox QAbstractItemView {color:#f3f6ff;background:#142135;selection-background-color:#205bc5;}
    """ if win.dark_mode else ""))
    dialog.setMinimumWidth(min(590, max(330, win.width() - 16), dialog.screen().availableGeometry().width() - 20))
    form = QFormLayout(dialog)
    form.setContentsMargins(18, 14, 18, 14)
    form.setHorizontalSpacing(16)
    form.setVerticalSpacing(8)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    opts = win.config.get("search_options", {})
    history = win.config.get("search_history", [])
    ink, fill = ("#cbdcf3", "#17253a") if win.dark_mode else ("#284668", "#eaf2fd")

    def hint(text):
        line = QLabel(text)
        line.setTextFormat(Qt.TextFormat.PlainText)
        line.setWordWrap(True)
        line.setStyleSheet(f"color:{ink}; background:{fill}; border-radius:4px; padding:6px 8px;")
        return line

    pane_roots = dedupe_search_roots(pane.get_all_tab_paths()) if hasattr(pane, "get_all_tab_paths") else dedupe_search_roots([root])
    if hasattr(win, "all_pane_tab_paths"):
        all_roots = dedupe_search_roots(win.all_pane_tab_paths(include_dormant=True))
    else:
        visible_panes = [p for p in getattr(win, "panes", (pane,)) if p.isVisible()] or list(getattr(win, "panes", (pane,)))
        all_roots = dedupe_search_roots(
            [p for pn in visible_panes for p in (pn.get_all_tab_paths() if hasattr(pn, "get_all_tab_paths") else ())]
        )

    location = hint("검색 위치   " + display_path(str(root)))
    location.setToolTip(str(root))
    form.addRow(location)
    scope = QComboBox()
    scope.setObjectName("search_scope")
    scope.addItems([
        "현재 폴더 안의 파일만",
        "현재 폴더와 모든 하위 폴더",
        f"선택한 항목 {len(selected)}개만 (폴더는 하위까지)",
        f"현재 패널의 열린 모든 탭 ({len(pane_roots)}개 폴더 · 하위 포함)",
        f"전체 패널의 열린 모든 탭 ({len(all_roots)}개 폴더 · 하위 포함)",
    ])
    saved_scope = opts.get("scope", 1)
    if not isinstance(saved_scope, int) or not (0 <= saved_scope < scope.count()):
        saved_scope = 1
    scope.setCurrentIndex(saved_scope)

    def show_scope(index):
        if index == 2:
            location.setText(f"검색 위치   선택한 파일 및 폴더 {len(selected)}개")
            location.setToolTip("\n".join(map(str, selected[:10])))
        elif index == 3:
            location.setText(f"검색 위치   현재 패널의 열린 탭 {len(pane_roots)}개 폴더 (하위 포함)")
            location.setToolTip("\n".join(pane_roots[:10]))
        elif index == 4:
            location.setText(f"검색 위치   전체 패널의 열린 탭 {len(all_roots)}개 폴더 (하위 포함)")
            location.setToolTip("\n".join(all_roots[:10]))
        else:
            location.setText("검색 위치   " + display_path(str(root)))
            location.setToolTip(str(root))
    scope.currentIndexChanged.connect(show_scope)
    show_scope(scope.currentIndex())
    form.addRow("어디에서 찾을까요?", scope)
    help_line = QLabel("입력한 조건을 모두 만족하는 파일을 찾습니다. 필요 없는 칸은 비워 두세요.")
    help_line.setWordWrap(True)
    form.addRow(help_line)
    fields = {}
    units = {}
    scales = {"바이트": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}
    for key, title, example in [
            ("name", "파일 이름에 포함", "예) 교육훈련계획서   ·   이름의 일부만 입력해도 됩니다"),
            ("extension", "파일 형식 (확장자)", "예) pptx, pdf, hwp   ·   여러 형식은 쉼표로 구분"),
            ("content", "본문에 포함", "예) 교육 일정   ·   파일 안에서 찾을 문구"),
            ("minimum", "최소 크기 (이상)", "이 크기 이상"),
            ("maximum", "최대 크기 (이하)", "이 크기 이하"),
            ("since", "수정일 범위 (시작)", "예) 2026-12-01   ·   이날부터"),
            ("until", "수정일 범위 (종료)", "예) 2026-12-14   ·   이날까지"),
            ("exclude", "건너뛸 폴더 이름", "예) 백업, 임시   ·   폴더 이름을 쉼표로 구분")]:
        if key == "name":
            field = QComboBox()
            field.setEditable(True)
            field.addItems(history)
            field.setEditText(opts.get(key, ""))
            field.lineEdit().setPlaceholderText(example)
            field.lineEdit().selectAll()
        else:
            field = QLineEdit(opts.get(key, DEFAULT_EXCLUDE if key == "exclude" else ""))
            field.setPlaceholderText(example)
        field.setObjectName("search_" + key)
        field.setToolTip(example)
        fields[key] = field
        if key in ("minimum", "maximum"):
            group = QHBoxLayout()
            group.addWidget(field, 1)
            unit = units[key] = QComboBox()
            unit.setObjectName("search_" + key + "_unit")
            unit.addItems(scales)
            unit.setAccessibleName(title + " 단위")
            unit.setCurrentText(opts.get(key + "_unit", "바이트" if field.text() else "MB"))
            if field.text().isdigit():
                field.setText(str(int(field.text()) // scales[unit.currentText()]))
            group.addWidget(unit)
            form.addRow(title, group)
        else:
            form.addRow(title, field)
        if key == "content":
            form.addRow(hint("여기서는 TXT, MD, CSV, HTML 등 텍스트 파일의 본문을 찾습니다.\n"
                             "PPTX·XLSX·HWPX·DOCX·PDF 본문은 빠른 검색에서 폴더를 등록하세요."))
        if key == "exclude":
            field.setCursorPosition(0)
            skip = QLabel("쉼표로 구분합니다. 비우면 기본 제외 폴더도 검색합니다.")
            skip.setWordWrap(True)
            form.addRow(skip)
    error = QLabel()
    error.setWordWrap(True)
    error.setStyleSheet("color:#ffac98;" if win.dark_mode else "color:#a12216;")
    error.hide()
    save_name = QLineEdit()
    if hasattr(win, "file_work"):
        save_name.setObjectName("search_save_name")
        save_name.setPlaceholderText("예) 교육 자료 찾기   ·   비워 두면 저장하지 않습니다")
        form.addRow("조건 저장 이름 (선택)", save_name)
    form.addRow(error)
    buttons = QDialogButtonBox()
    quick = buttons.addButton("빠른 검색…", QDialogButtonBox.ButtonRole.ActionRole)
    quick.setAutoDefault(False)
    quick.clicked.connect(dialog.reject)
    quick.clicked.connect(win.open_quick)
    submit = buttons.addButton("찾기", QDialogButtonBox.ButtonRole.AcceptRole)
    submit.setObjectName("Primary")
    submit.setDefault(True)
    buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
    form.addRow(buttons)
    buttons.rejected.connect(dialog.reject)

    def accept():
        values = {k: (f.currentText() if k == "name" else f.text()).strip() for k, f in fields.items()}
        values["scope"] = scope.currentIndex()
        error.show()
        for key, unit in units.items():
            values[key + "_unit"] = unit.currentText()
            if values[key]:
                if not values[key].isdecimal() or len(values[key]) > 18 or int(values[key]) <= 0:
                    error.setText("파일 크기는 1 이상의 정수로 입력하거나 비워 두세요.")
                    fields[key].setFocus()
                    return
                values[key] = str(int(values[key]) * scales[unit.currentText()])
        try:
            bounds(values)
        except (ValueError, OverflowError, OSError) as exc:
            error.setText(str(exc) if str(exc).startswith(("파일 크기", "수정일")) else
                          "수정한 날짜를 2026-12-14처럼 연도-월-일 순으로 입력하세요.")
            return
        text_types = set(api["TEXT_PREVIEW_EXTENSIONS"]) | set(api["HTML_EXTENSIONS"])
        types = extensions(values["extension"])
        if values["extension"] and not types:
            error.setText("확장자를 pptx, pdf처럼 입력하세요.")
            return
        if values["content"] and types and not types.intersection(text_types):
            error.setText("선택한 형식은 본문 검색을 지원하지 않습니다. 본문 칸을 비워 주세요.")
            return
        if values["scope"] == 2 and not selected:
            error.setText("먼저 파일이나 폴더를 선택하세요.")
            return
        if values["scope"] == 3 and not pane_roots:
            error.setText("현재 패널에 검색할 수 있는 폴더 탭이 없습니다.")
            return
        if values["scope"] == 4 and not all_roots:
            error.setText("전체 패널에 검색할 수 있는 폴더 탭이 없습니다.")
            return
        run_values = dict(values)
        if values["scope"] == 3:
            run_values["roots"] = pane_roots
        elif values["scope"] == 4:
            run_values["roots"] = all_roots
        name = save_name.text().strip()
        if name:
            try:
                if not win.file_work.save_search(name, root, selected, values):
                    return
            except Exception as exc:
                error.setText(str(exc))
                return
        win.config["search_options"] = values
        term = values["name"]
        win.config["search_history"] = list(dict.fromkeys(([term] if term else []) + history))[:10]
        dialog.accept()
        start(win, pane, root, selected, run_values, api)
        win.save_config()

    buttons.accepted.connect(accept)
    fields["name"].setFocus()
    dialog.exec()
    dialog.deleteLater()
