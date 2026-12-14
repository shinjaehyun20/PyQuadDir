"""Qt delivery for AsyncScanCoordinator. Workers receive snapshots, never widgets."""
import ctypes
import sys
from concurrent.futures import CancelledError
from functools import lru_cache
from hashlib import file_digest
from pathlib import Path
from queue import Queue, Full, Empty
from threading import Event, Lock
from time import monotonic
from types import SimpleNamespace

from PyQt6 import sip
from PyQt6.QtCore import QTimer, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPixmap
from pyquaddir_xray_diff import AsyncScanCoordinator


class Jobs:
    def __init__(self, window):
        self.window = window
        self.coordinator = AsyncScanCoordinator(max_workers=4)
        self.active = {}
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.poll)

    def start(self, owner, kind, work, receive, finish=None, error=None):
        key = f"{kind}:{id(owner)}"
        self.cancel(owner, kind)
        stop, queue = Event(), Queue(8)

        def emit(value):
            while not stop.is_set():
                try:
                    queue.put(value, timeout=.025)
                    return
                except Full:
                    pass
            raise CancelledError

        token, future = self.coordinator.submit_latest(key, work, stop, emit)
        self.active[key] = SimpleNamespace(owner=owner, stop=stop, queue=queue, token=token,
                                           future=future, receive=receive, finish=finish, error=error)
        if not self.timer.isActive():
            self.timer.start(3)
        return future

    def is_active(self, owner, kind):
        return f"{kind}:{id(owner)}" in self.active

    def cancel(self, owner, kind=None):
        for key, job in list(self.active.items()):
            if job.owner is owner and (kind is None or key.startswith(kind + ":")):
                self.active.pop(key)
                job.stop.set()
                job.future.cancel()

    def poll(self):
        deadline = monotonic() + .009
        for key, job in list(self.active.items()):
            if self.active.get(key) is not job:
                continue
            if sip.isdeleted(job.owner):
                self.cancel(job.owner)
                continue
            if not self.coordinator.is_current(key, job.token):
                continue
            try:
                while monotonic() < deadline:
                    done = job.future.done()
                    try:
                        value = job.queue.get_nowait()
                    except Empty:
                        if done:
                            self.active.pop(key)
                            result = job.future.result()
                            if job.finish:
                                job.finish(result)
                        break
                    job.receive(value)
                    if self.active.get(key) is not job:
                        break
            except Exception as exc:
                job.stop.set()
                if self.active.get(key) is job:
                    self.active.pop(key)
                (job.error or self.window.show_status_message)(str(exc))
            if key in self.active:
                self.active[key] = self.active.pop(key)
            if monotonic() >= deadline:
                break
        if not self.active:
            self.timer.stop()

    def shutdown(self):
        self.timer.stop()
        for job in list(self.active.values()):
            self.cancel(job.owner)
        self.coordinator.shutdown(wait=False)


class _ShellFileInfo(ctypes.Structure):
    _fields_ = [("icon", ctypes.c_void_p), ("index", ctypes.c_int),
                ("attributes", ctypes.c_uint), ("display", ctypes.c_wchar * 260),
                ("type_name", ctypes.c_wchar * 80)]


def _shell_image(ext):
    # SHGFI_USEFILEATTRIBUTES asks for the association, never the actual file.
    # Use WinDLL for both ends of the COM apartment lifetime. Shell cleanup
    # on a new Windows profile can take seconds and must release the GIL.
    ole = ctypes.windll.ole32
    info = _ShellFileInfo()
    hr = ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    if hr < 0 and hr != -2147417850:  # RPC_E_CHANGED_MODE: already initialized
        raise OSError(f"COM initialization failed ({hr})")
    try:
        flags = 0x100 | 0x10  # SHGFI_ICON | SHGFI_USEFILEATTRIBUTES
        ok = ctypes.windll.shell32.SHGetFileInfoW("file" + ext, 0x80, ctypes.byref(info),
                                                 ctypes.sizeof(info), flags)
        if not ok or not info.icon:
            raise OSError("No shell icon handle")
        if info.index != 0:
            return QImage.fromHICON(info.icon)
    finally:
        if info.icon:
            ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(info.icon))
        if hr >= 0:
            ole.CoUninitialize()


# Several panes may request the same uncached association during startup.
# Serialize cache misses off the GUI thread. Do not cache failed shell calls.
_icon_lock = Lock()
_cached_shell_image = lru_cache(maxsize=256)(_shell_image)


def file_type_image(ext, stop=None):
    if sys.platform == "win32" and len(ext) <= 32 and ext[1:].isalnum():
        # A slow shell handler must not tie up the other three scan workers.
        # Use the extension badge if another pane is still fetching its icon.
        if not _icon_lock.acquire(timeout=.025):
            return None
        try:
            if stop is None or not stop.is_set():
                return _cached_shell_image(ext)
        except (ImportError, OSError, AttributeError):
            pass
        finally:
            _icon_lock.release()
    return None


def _extension_badge(ext):
    label = "JSON" if ext == ".json" else ext[1:4].upper()
    if not label.isalnum():
        return None
    color = {".xlsx": "#14764c", ".xls": "#14764c", ".docx": "#205fbd",
             ".pptx": "#c54a21", ".md": "#245da8", ".json": "#915112",
             ".pdf": "#bb3038"}.get(ext, "#475569")
    image = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(2, 4, 60, 56, 9, 9)
        painter.setPen(Qt.GlobalColor.white)
        font = painter.font()
        font.setFamily("Segoe UI" if sys.platform == "win32" else "Sans Serif")
        font.setBold(True)
        font.setPixelSize({3: 20, 4: 17}.get(len(label), 28))
        painter.setFont(font)
        painter.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, label)
    finally:
        painter.end()
    return image


@lru_cache(maxsize=512)
def thumbnail(path, size, mtime_ns, px, digest):
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    original = reader.size()
    if original.isValid() and max(original.width(), original.height()) > px:
        reader.setScaledSize(original.scaled(QSize(px, px), Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


def load_directory(tab, collect, extensions, complete):
    jobs = tab.main_window.jobs
    path = Path(tab.current_path)
    details = tab.view_mode in ("details", "content")
    view = tab.table if details else tab.icon_list
    tab.stack.setCurrentWidget(view)
    # Keep stale rows inaccessible until the last batch has gone. Clearing
    # 20k rows at once can block the event loop even before the first scan.
    if hasattr(tab, "_clear_timer"):
        tab._clear_timer.stop()
        tab._clear_timer.deleteLater()
    timer = tab._clear_timer = QTimer(tab)
    cleared = Event()
    rows_visible = Event()
    tab._thumbnails_ready = 0
    tab.table.clearSelection()
    tab.icon_list.clearSelection()

    def discard():
        rows = tab.table.rowCount()
        count = tab.icon_list.count()
        if rows:
            tab.table.setRowCount(max(0, rows - 768))
        if count:
            tab.icon_list.model().removeRows(max(0, count - 768), min(count, 768))
        if rows <= 768 and count <= 768:
            timer.stop()
            tab.stack.setEnabled(True)
            cleared.set()

    timer.timeout.connect(discard)
    discard()
    if not cleared.is_set():
        tab.stack.setEnabled(False)
        timer.start(2)
    if hasattr(tab, "_filter_timer"):
        tab._filter_timer.stop()
    tab._loading = True
    tab._sizes = {}
    tab._dir_count = tab._file_count = tab._total_bytes = 0
    tab._select_after_load = None
    tab._after_load = []
    icons = tab.main_window.show_icons
    px = (40 if tab.view_mode == "content" else 22) if details else tab.extra_zoom_px
    tab.statusUpdated.emit("폴더 읽는 중…")

    def scan(stop, emit):
        while not cleared.wait(.02):
            if stop.is_set():
                return
        targets = []
        seen = set()
        failures = []
        def send(batch):
            if stop.is_set():
                return
            emit(("rows", batch))
            if icons:
                # Deliver the first rows before asking the shell for type icons.
                for rec in batch:
                    ext = rec["ext"]
                    if not ext or rec["is_dir"]:
                        continue
                    if ext in extensions:
                        targets.append(rec["path"])
                    elif ext not in seen:
                        if stop.is_set():
                            return
                        # The initial four scans start during window construction.
                        # Let the GUI consume the first rows before starting the
                        # Windows shell, even on a machine with a cold icon cache.
                        while not rows_visible.wait(.025):
                            if stop.is_set():
                                return
                        seen.add(ext)
                        emit(("type", (ext, file_type_image(ext, stop))))
            failures.extend(r["error"] for r in batch if r.get("error"))
        collect(stop, send)
        emit(("ready", None))
        for name in targets:
            if stop.is_set():
                return
            try:
                st = Path(name).stat()
                with open(name, "rb") as stream:
                    digest = file_digest(stream, "sha256").digest()
                img = thumbnail(name, st.st_size, st.st_mtime_ns, px, digest)
                if img.isNull():
                    raise ValueError("이미지 형식 오류")
                emit(("image", (name, img)))
            except (OSError, ValueError) as exc:
                failures.append(f"{Path(name).name} · {exc}")
        return failures

    items = {}
    pending = {}
    type_icons = {}
    first = True

    def receive(message):
        nonlocal first
        kind, value = message
        if kind == "image":
            name, img = value
            item = items.get(name)
            if item is not None and not sip.isdeleted(item):
                item.setIcon(QIcon(QPixmap.fromImage(img)))
                tab._thumbnails_ready += 1
        elif kind == "type":
            ext, image = value
            if image is None:
                image = _extension_badge(ext)
            icon = QIcon(QPixmap.fromImage(image)) if image is not None else None
            type_icons[ext] = icon
            for item in pending.pop(ext, ()):
                if icon and not sip.isdeleted(item):
                    item.setIcon(icon)
        elif kind == "rows":
            start = tab.table.rowCount() if details else tab.icon_list.count()
            populate = tab._populate_table_view if details else tab._populate_icon_view
            populate(path, value, first and path.parent != path, append=not first)
            end = tab.table.rowCount() if details else tab.icon_list.count()
            file_types = {}
            for rec in value:
                tab._sizes[rec["path"]] = rec["size_b"]
                if rec["is_dir"]:
                    tab._dir_count += 1
                else:
                    if icons and rec["ext"]:
                        file_types[rec["path"]] = rec["ext"]
                    tab._file_count += 1
                    tab._total_bytes += rec["size_b"]
            keyword = tab.filter_edit.text().lower().strip()
            for row in range(start, end):
                item = tab.table.item(row, 0) if details else tab.icon_list.item(row)
                if not item.data(Qt.ItemDataRole.UserRole + 1):
                    name = item.data(Qt.ItemDataRole.UserRole)
                    work = getattr(tab.main_window, "file_work", None)
                    if work and work.data["tags"]:
                        work.decorate(item, name)
                    ext = file_types.get(name)
                    if ext in extensions:
                        items[name] = item
                    elif ext and ext not in type_icons:
                        pending.setdefault(ext, []).append(item)
                    elif type_icons.get(ext):
                        item.setIcon(type_icons[ext])
                    if keyword and keyword not in item.text().lower():
                        if details:
                            tab.table.setRowHidden(row, True)
                        else:
                            item.setHidden(True)
            if first:
                tab._reset_safe_focus_index()
            first = False
            tab.statusUpdated.emit(f"폴더 읽는 중 · {end:,}개")
            rows_visible.set()
        else:
            tab.update_status_summary()
            if complete:
                complete()
            if tab._select_after_load:
                tab._select_loaded(tab._select_after_load)

    def finished(failures):
        tab._loading = False
        if failures:
            tab.statusUpdated.emit(f"읽기 실패 {len(failures)}개 · {failures[0]}")
        for callback in getattr(tab, "_after_load", []):
            callback()
        tab._after_load = []

    jobs.start(tab, "folder", scan, receive, finished, lambda reason: finished([reason]))


def dialog_job(dialog, label, work, done, kind="operation"):
    jobs = dialog.window().parent().jobs
    dialog.finished.connect(lambda *_: jobs.cancel(dialog))
    label.setText("처리 중…  Esc로 취소")
    jobs.start(dialog, kind, work, label.setText, done, lambda reason: label.setText("실패 · " + reason))



def collector(tab, method, factory, size_bucket):
    # Bind display options on the GUI thread before dispatching any work.
    win = tab.main_window
    path = Path(tab.current_path)
    opts = SimpleNamespace(main_window=SimpleNamespace(show_hidden_files=win.show_hidden_files,
                           show_file_extensions=win.show_file_extensions), sort_by=tab.sort_by,
                           sort_asc=tab.sort_asc, folders_first=win.config.get("folders_first", True))
    grouping = tab.group_by if tab.view_mode in ("details", "content") else "none"
    grouped = grouping != "none"
    decorate = factory(path) if factory else None
    flat = getattr(tab, "_flat_view_enabled", False)

    def run(stop, send):
        opts.stop = stop
        def publish(records):
            if not stop.is_set():
                send(decorate(records) if decorate else records)

        if not grouped and opts.sort_by == "name" and not flat:
            opts.stream = publish
        rows = method(opts, path) if not flat else []
        if grouped or flat:
            rows = decorate(rows) if decorate else rows
            if grouped:
                groups = {}
                for row in rows:
                    if grouping == "type":
                        label = "폴더" if row["is_dir"] else row["type_str"]
                    elif grouping == "size":
                        label = size_bucket(row["size_b"], row["is_dir"])
                    else:
                        label = row["day_group"]
                    groups.setdefault(label, []).append(row)
                rows = []
                for label, members in sorted(groups.items()):
                    members[0]["heading"] = f"{label} ({len(members)}개)"
                    rows.extend(members)
            for pos in range(0, max(len(rows), 1), 96):
                if stop.is_set():
                    break
                send(rows[pos:pos+96])
        else:
            for pos in range(0, max(len(rows), 1), 96):
                if stop.is_set():
                    break
                publish(rows[pos:pos+96])
    return run


def filter_rows(tab, keyword):
    if hasattr(tab, "_filter_timer"):
        tab._filter_timer.stop()
        tab._filter_timer.deleteLater()
    timer = tab._filter_timer = QTimer(tab)
    view = tab.stack.currentWidget()
    table = view is tab.table
    total = view.rowCount() if table else view.count()
    row = 0

    def apply():
        nonlocal row
        end = min(total, row + 192)
        while row < end:
            item = view.item(row, 0) if table else view.item(row)
            if item and not item.data(Qt.ItemDataRole.UserRole + 1):
                hidden = keyword not in item.text().lower()
                if table:
                    view.setRowHidden(row, hidden)
                else:
                    item.setHidden(hidden)
            row += 1
        if row == total:
            timer.stop()

    timer.timeout.connect(apply)
    timer.start(2)
    apply()
