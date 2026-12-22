"""Staged transfers. Queued destinations must be new and never replace a collision."""
from collections import deque
from concurrent.futures import CancelledError
from hashlib import sha256
from pathlib import Path
from threading import Event
from time import monotonic
import os
import shutil
import stat
import tempfile

from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QMessageBox, QProgressBar, QPushButton, QVBoxLayout
from PyQt6.QtCore import Qt
from pyquaddir_work import PRIVATE, check_move_unlocked, format_transfer_error, identity, move_new, vacant, _check_path


def safe_directory(path):
    path = Path(path).absolute()
    for parent in (path, *path.parents):
        if not stat.S_ISDIR(_check_path(parent).st_mode):
            raise NotADirectoryError(str(parent))
    return path.resolve(strict=True)


def _digest(path, check):
    h = sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024**2):
            check()
            h.update(block)
    return h.digest()


def transfer(source, target, mode, check, progress, *, before_publish=None):
    """Publish each top-level item once. Do not follow links or remove unverified files."""
    src, dst = Path(source).absolute(), Path(target).absolute()
    if mode not in {"copy", "move", "tree"} or not src.name or not dst.name:
        raise ValueError("작업 경로나 종류를 확인하세요.")
    check()
    safe_directory(src.parent)
    parent = safe_directory(dst.parent)
    _check_path(src)
    if src.is_dir() and parent.is_relative_to(src.resolve(strict=True)):
        raise ValueError("원본 내부에는 만들 수 없습니다.")
    if mode == "tree" and not src.is_dir():
        raise ValueError("폴더를 선택하세요.")
    vacant(dst)
    if mode == "move" and src.stat().st_dev == parent.stat().st_dev:
        check()
        move_new(src, dst)
        return
    files, dirs, total = [], [], 0
    todo = [src]
    while todo:
        check()
        path = todo.pop()
        info = _check_path(path)
        if stat.S_ISDIR(info.st_mode):
            dirs.append(path)
            with os.scandir(path) as entries:
                for e in entries:
                    check()
                    if e.name.casefold() in PRIVATE:
                        if mode == "move":
                            raise ValueError("보관 파일이 있는 폴더는 다른 드라이브로 일괄 이동할 수 없습니다.")
                        continue
                    todo.append(Path(e.path))
        elif stat.S_ISREG(info.st_mode):
            if mode != "tree":
                files.append((path, identity(path)))
                total += info.st_size
        else:
            raise ValueError(f"일반 파일이 아닙니다 · {path.name}")
    if mode == "move":
        for path, _stamp in files:
            check_move_unlocked(path)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".pyquaddir-transfer-") as tmp:
        stage = Path(tmp) / "item"
        for folder in dirs:
            check()
            (stage / folder.relative_to(src)).mkdir()
        completed = 0
        for path, stamp in files:
            check()
            out = stage / path.relative_to(src)
            if stamp != identity(path):
                raise ValueError(f"원본이 바뀌었습니다 · {path.name}")
            if os.name == "nt":
                import win32file
                def on_bytes(size, sent, *_):
                    try:
                        check()
                        progress(completed+min(sent, stamp[2]), total, path.name)
                    except CancelledError:
                        return win32file.PROGRESS_CANCEL
                    return win32file.PROGRESS_CONTINUE
                try:
                    win32file.CopyFileEx(str(path), str(out), on_bytes, Data=None,
                                         Cancel=False, CopyFlags=win32file.COPY_FILE_FAIL_IF_EXISTS)
                except Exception:
                    check()
                    raise
            else:
                with path.open("rb") as reader, out.open("xb") as writer:
                    while chunk := reader.read(1024**2):
                        check()
                        writer.write(chunk)
                        progress(completed + writer.tell(), total, path.name)
                shutil.copystat(path, out)
            check()
            if stamp != identity(path) or out.stat().st_size != stamp[2]:
                raise ValueError(f"복사 중 파일이 바뀌었습니다 · {path.name}")
            if mode == "move" and _digest(path, check) != _digest(out, check):
                raise ValueError(f"복사본 내용이 다릅니다 · {path.name}")
            completed += stamp[2]
            progress(completed, total, path.name)
        check()
        if safe_directory(dst.parent) != parent:
            raise ValueError("대상 폴더가 변경되었습니다.")
        if before_publish:
            before_publish(stage)
            check()
        move_new(stage, dst)
    if mode == "move":
        # Commit is not interruptible. Only remove entries that were actually copied.
        try:
            for path, stamp in files:
                if stamp != identity(path):
                    raise ValueError(str(path))
            for path, stamp in files:
                if stamp != identity(path):
                    raise ValueError(str(path))
                path.unlink()
            for path in reversed(dirs):
                path.rmdir()
        except Exception as exc:
            raise ValueError(f"대상에 복사 완료 · 원본 정리 미완료 · {exc}") from exc


class Transfers(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.pending = deque()
        self.active = None
        self.paused, self.cancelled = Event(), Event()
        self._batch_errors: list[str] = []
        self._batch_ok: int = 0
        self.setWindowTitle("파일 작업 대기열")
        self.resize(660, 350)
        layout = QVBoxLayout(self)
        self.rows = QListWidget()
        layout.addWidget(self.rows)
        self.status = QLabel("대기 중인 파일이 없습니다.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        line = QHBoxLayout()
        layout.addLayout(line)
        for name, fn in [("일시정지", self.pause), ("현재 취소", self.cancel_one),
                         ("모두 취소", self.cancel_all), ("숨기기", self.hide)]:
            btn = QPushButton(name)
            btn.clicked.connect(fn)
            line.addWidget(btn)
            if name == "일시정지":
                self.pause_button = btn

    def enqueue(self, paths, directory, mode, target=None):
        if not self.active and not self.pending:
            self._batch_errors.clear()
            self._batch_ok = 0
        label = {"copy":"복사", "tree":"폴더 구조", "move":"이동"}[mode]
        for src in dict.fromkeys(map(Path, paths)):
            dst = Path(target) if target else Path(directory) / src.name
            if target is None and src == dst and mode in ("copy", "tree"):
                from pyquaddir import get_unique_target_path
                dst = get_unique_target_path(dst.parent, f"{src.stem} - 복사본{src.suffix}")
            self.rows.addItem(f"대기  ·  {label}  ·  {src.name}  →  {dst}")
            item = self.rows.item(self.rows.count()-1)
            item.setToolTip(f"{src}\n{dst}")
            self.pending.append((src, dst, mode, item))
        self.show()
        self.start_next()

    def pause(self):
        if self.paused.is_set():
            self.paused.clear()
            self.pause_button.setText("일시정지")
            self.start_next()
        elif self.active:
            self.paused.set()
            self.pause_button.setText("계속")

    def cancel_one(self):
        if self.active:
            self.cancelled.set()
        if self.paused.is_set():
            self.pause()

    def cancel_all(self):
        while self.pending:
            item = self.pending.popleft()[3]
            item.setText(item.text().replace("대기", "취소", 1))
        self.cancel_one()

    def start_next(self):
        if self.active or self.paused.is_set() or not self.pending:
            return
        self.active = self.pending.popleft()
        src, dst, mode, item = self.active
        label = item.text().split("  ·  ", 1)[1]
        item.setText("처리 중  ·  " + label)
        self.status.setText(f"{src.name} · 대상 확인 중")
        self.progress.setRange(0, 0)
        self.cancelled.clear()
        paused, cancelled = self.paused, self.cancelled

        def run(stop, emit):
            tick = 0
            def check():
                while paused.is_set() and not stop.is_set() and not cancelled.wait(.06):
                    pass
                if stop.is_set() or cancelled.is_set():
                    raise CancelledError
            def report(done, total, name):
                nonlocal tick
                if monotonic() - tick > .08:
                    tick = monotonic()
                    emit((done, total, name))
            try:
                transfer(src, dst, mode, check, report)
                return "완료"
            except CancelledError:
                return "취소"

        def progress(row):
            done, total, name = row
            self.progress.setRange(0, 100)
            self.progress.setValue(int(100*done/max(1, total)))
            self.status.setText(f"{name}  ·  {done:,} / {total:,} B")

        def finish(message, error_detail=None):
            item.setText(message + "  ·  " + label)
            self.progress.setRange(0, 100)
            self.progress.setValue(100 if message == "완료" else 0)
            self.status.setText((error_detail or message) + "  ·  " + dst.name if not error_detail else error_detail)
            if message == "완료":
                self._batch_ok += 1
                if mode == "move" and self.win.clipboard_mode == "move":
                    self.win.clipboard_paths = [p for p in self.win.clipboard_paths if Path(p) != src]
            elif error_detail:
                self._batch_errors.append(error_detail)
            self.active = None
            if self.pending:
                self.start_next()
            else:
                if self.paused.is_set():
                    self.pause()
                batch_errors = list(self._batch_errors)
                batch_ok = self._batch_ok
                self._batch_errors.clear()
                self._batch_ok = 0
                self.win.refresh_all_panes()
                if batch_errors:
                    self.win.show_status_message(
                        f"파일 작업 중 {len(batch_errors)}건 실패 (성공 {batch_ok}건)", 6000
                    )
                    self.show()
                    self.raise_()
                    QMessageBox.warning(self.win, "파일 이동/복사 실패", "\n".join(batch_errors[:10]))
                else:
                    self.win.show_status_message("파일 작업 대기열 처리가 끝났습니다.")

        def on_error(error):
            friendly = format_transfer_error(src.name, mode, error)
            finish("실패 · " + friendly, error_detail=friendly)

        self.win.jobs.start(self, "transfers", run, progress, finish, on_error)
