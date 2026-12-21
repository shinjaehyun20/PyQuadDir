"""Named Google Drive shortcut targets. Only inspect the local desktop mount."""
import ctypes
import os
import sys
from collections import Counter
from pathlib import Path, PureWindowsPath

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QPushButton, QStyle, QVBoxLayout)

INDEX = ".shortcut-targets-by-id"


def mount_indexes():
    """Do not touch mapped SMB drives or removable media during discovery."""
    if sys.platform != "win32":
        return
    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    for n in range(26):
        root = f"{chr(65+n)}:\\"
        if mask & (1 << n) and kernel.GetDriveTypeW(root) == 3:
            yield Path(root) / INDEX


def shared_parts(path):
    p = PureWindowsPath(path)
    if (not p.is_absolute() or len(p.drive) != 2 or len(p.parts) < 2
            or p.parts[1].casefold() != INDEX or ".." in p.parts):
        return ()
    return p.parts


def is_index_path(path):
    return len(shared_parts(path)) in (2, 3)


def shared_tab_label(path, peers):
    parts = shared_parts(path)
    if len(parts) != 4:
        return None
    shared = sorted({p for p in peers if len(shared_parts(p)) == 4
                     and PureWindowsPath(p).name.casefold() == parts[-1].casefold()})
    return f"{parts[-1]} (공유 {shared.index(path)+1})" if path in shared else parts[-1]


def display_path(path):
    parts = shared_parts(path)
    if len(parts) < 4:
        return path
    return "공유 문서함  ›  " + "  ›  ".join(parts[3:])


def discover(stop, emit):
    # Never list files *inside* a shared folder here, or follow directory links.
    folders, mounted, skipped = [], 0, 0
    for index in mount_indexes():
        if stop.is_set():
            return
        try:
            with os.scandir(index) as entries:
                mounted += 1
                for entry in entries:
                    if stop.is_set():
                        return
                    try:
                        if not entry.is_dir(follow_symlinks=False):
                            continue
                        with os.scandir(entry.path) as children:
                            for child in children:
                                if stop.is_set():
                                    return
                                if child.is_dir(follow_symlinks=False):
                                    folders.append(Path(child.path))
                    except OSError:
                        skipped += 1
        except FileNotFoundError:
            continue
        except OSError:
            skipped += 1
    folders.sort(key=lambda p: (p.name.casefold(), str(p)))
    return folders, mounted, skipped


class SharedFolders(QDialog):
    def __init__(self, win, new_tab=False):
        super().__init__(win)
        self.win = win
        self.pane = win.active_pane()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Google Drive 공유 문서함")
        self.resize(540, 510)
        ink, surface, border = (("#f1f5f9", "#1e293b", "#475569") if win.dark_mode else
                                ("#1e293b", "#ffffff", "#cbd5e1"))
        self.setStyleSheet(f"""
            QPushButton {{color:{ink}; background:{surface}; border:1px solid {border};
                         padding:6px 14px; border-radius:5px;}}
            QPushButton:default {{background:#2563eb; color:white; border-color:#2563eb;}}
            QPushButton:hover {{background:#1d4ed8; color:white;}}
            QPushButton:focus {{border:2px solid #38bdf8; padding:5px 13px;}}
            QPushButton:disabled {{color:#94a3b8; background:{surface}; border-color:{border};}}
            QListWidget {{border:1px solid {border}; border-radius:6px; padding:4px;}}
            QLineEdit {{padding:6px 9px;}}
        """)
        if hasattr(win, "_apply_native_titlebar"):
            win._apply_native_titlebar(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        top = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("공유 폴더 이름으로 찾기")
        self.query.setClearButtonEnabled(True)
        self.query.setMinimumHeight(32)
        self.query.setAccessibleName("공유 폴더 이름")
        self.reload_button = QPushButton("새로고침")
        self.reload_button.clicked.connect(self.reload)
        top.addWidget(self.query, 1)
        top.addWidget(self.reload_button)
        layout.addLayout(top)
        self.listing = QListWidget()
        self.listing.setAccessibleName("공유받은 폴더")
        self.listing.setAlternatingRowColors(True)
        self.listing.setIconSize(QSize(20, 20))
        layout.addWidget(self.listing, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        self.new_tab = QPushButton("새 탭에서 열기")
        self.open_here = QPushButton("열기")
        close = QPushButton("닫기")
        for button in (self.new_tab, self.open_here, close, self.reload_button):
            button.setAutoDefault(False)
        (self.new_tab if new_tab else self.open_here).setDefault(True)
        controls.addWidget(self.new_tab)
        controls.addStretch()
        controls.addWidget(close)
        controls.addWidget(self.open_here)
        layout.addLayout(controls)
        self.query.textChanged.connect(self.filter_list)
        self.listing.itemActivated.connect(lambda _: self.open_folder(new_tab))
        self.new_tab.clicked.connect(lambda: self.open_folder(True))
        self.open_here.clicked.connect(lambda: self.open_folder(False))
        close.clicked.connect(self.reject)
        self.finished.connect(lambda _: win.jobs.cancel(self))
        self.reload()

    def busy(self, active):
        for widget in (self.listing, self.reload_button, self.query):
            widget.setEnabled(not active)
        for button in (self.open_here, self.new_tab):
            button.setEnabled(not active and self.listing.currentItem() is not None)

    def reload(self):
        self.listing.clear()
        self.busy(True)
        self.status.setText("Google Drive에서 폴더를 찾고 있습니다. Esc로 닫을 수 있습니다.")
        self.win.jobs.start(self, "shared", discover, None, self.show_folders, self.failed)

    def failed(self, reason):
        self.busy(False)
        self.status.setText("폴더를 열 수 없습니다. Drive 연결과 공유 권한을 확인한 뒤 새로고침하세요.")

    def show_folders(self, result):
        paths, mounted, self.skipped = result
        counts = Counter(p.name.casefold() for p in paths)
        seen = Counter()
        icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        for path in paths:
            key = path.name.casefold()
            seen[key] += 1
            label = path.name
            if counts[key] > 1:
                label += f"  ({path.drive} {seen[key]})"
            item = QListWidgetItem(icon, label)
            item.setSizeHint(QSize(0, 32))
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.listing.addItem(item)
        self.busy(False)
        if not mounted:
            self.status.setText("Google Drive가 연결되지 않았습니다. 데스크톱용 Drive 연결을 확인하세요.")
        elif not paths:
            self.status.setText("권한을 확인한 뒤 새로고침하세요." if self.skipped else
                                "표시할 폴더가 없습니다. Drive 웹에서 공유 폴더의 바로가기를 내 드라이브에 추가한 뒤 새로고침하세요.")
        else:
            self.filter_list()
        self.query.setFocus()

    def filter_list(self):
        if not self.listing.count():
            return
        needle = self.query.text().strip().casefold()
        visible = []
        for i in range(self.listing.count()):
            item = self.listing.item(i)
            item.setHidden(needle not in item.text().casefold())
            if not item.isHidden():
                visible.append(i)
        self.listing.setCurrentRow(visible[0] if visible else -1)
        self.busy(False)
        note = f"폴더 {len(visible)}개" if visible else "일치하는 폴더가 없습니다."
        if self.skipped:
            note += f"  ·  읽을 수 없는 경로 {self.skipped}개"
        self.status.setText(note)

    def open_folder(self, new_tab):
        item = self.listing.currentItem()
        if item is None or item.isHidden() or not self.listing.isEnabled():
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        self.busy(True)
        self.status.setText("폴더를 확인하고 있습니다…")

        def check(stop, emit):
            with os.scandir(path) as entries:
                next(entries, None)  # Some providers report access errors on first read.

        def enter(_):
            tab = self.pane.current_tab()
            if new_tab or tab is None:
                self.pane.add_new_tab(preset_tab={"path": path, "view": self.win.default_view_mode, "name": ""})
            else:
                tab._enter_directory(path, True)
            self.accept()

        self.win.jobs.start(self, "shared", check, None, enter, self.failed)


def show_shared(win, new_tab=False):
    dialog = SharedFolders(win, new_tab)
    dialog.open()
