# File: tests/test_locked_file_move.py
"""열려 있는(잠긴) 파일 이동 시 사전 차단, 교차 드라이브 복사본 방지 및 경고 UI 회귀 테스트."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pyquaddir_transfers import Transfers, transfer
from pyquaddir_work import check_move_unlocked, format_transfer_error


def _open_exclusive_handle(path: Path):
    import win32file

    return win32file.CreateFile(
        str(path),
        win32file.GENERIC_READ | win32file.GENERIC_WRITE,
        win32file.FILE_SHARE_READ,  # no FILE_SHARE_DELETE -> simulates Office/editor lock
        None,
        win32file.OPEN_EXISTING,
        0,
        None,
    )


def _close_handle(handle) -> None:
    import win32file

    win32file.CloseHandle(handle)


@pytest.mark.skipif(os.name != "nt", reason="Windows file sharing lock required")
def test_check_move_unlocked_detects_windows_open_file(tmp_path: Path) -> None:
    locked = tmp_path / "open_spec.pptx"
    locked.write_bytes(b"pptx-data")

    handle = _open_exclusive_handle(locked)
    try:
        with pytest.raises(PermissionError) as exc_info:
            check_move_unlocked(locked)
        assert exc_info.value.winerror in (32, 33)
    finally:
        _close_handle(handle)

    # 닫은 뒤에는 통과해야 한다.
    check_move_unlocked(locked)


def test_format_transfer_error_human_friendly_korean() -> None:
    err = PermissionError(13, "다른 프로세스가 파일을 사용 중입니다.", "doc.pptx", 32)
    msg = format_transfer_error("doc.pptx", "move", err)
    assert "열려 있어 잠겨 있습니다" in msg
    assert "파일을 닫은 뒤 다시 시도하세요" in msg
    assert "이동 불가" in msg

    msg_str = format_transfer_error("sheet.xlsx", "move", "[WinError 32] The process cannot access the file")
    assert "열려 있어 잠겨 있습니다" in msg_str
    assert "파일을 닫은 뒤 다시 시도하세요" in msg_str


@pytest.mark.skipif(os.name != "nt", reason="Windows file sharing lock required")
def test_transfer_blocks_cross_drive_locked_move_before_copy(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    dst_dir = tmp_path / "dst"
    src_dir.mkdir()
    dst_dir.mkdir()
    src = src_dir / "report.pptx"
    src.write_bytes(b"important-content")
    dst = dst_dir / "report.pptx"

    dst_dir_norm = os.path.normcase(os.path.abspath(str(dst_dir)))
    orig_stat = Path.stat

    def fake_stat(self: Path, *args, **kwargs):
        st = orig_stat(self, *args, **kwargs)
        if os.path.normcase(os.path.abspath(str(self))) == dst_dir_norm:
            # Simulate different st_dev (cross-drive move)
            return type(
                "FakeStat",
                (),
                {name: getattr(st, name) for name in dir(st) if name.startswith("st_")}
                | {"st_dev": st.st_dev + 999},
            )()
        return st

    handle = _open_exclusive_handle(src)
    try:
        with patch.object(Path, "stat", fake_stat):
            with pytest.raises(PermissionError) as exc_info:
                transfer(src, dst, "move", lambda: None, lambda *_a: None)
            assert exc_info.value.winerror in (32, 33)
        assert src.exists()
        assert not dst.exists()
    finally:
        _close_handle(handle)


@pytest.mark.skipif(os.name != "nt", reason="Windows file sharing lock required")
def test_drop_on_locked_file_shows_warning_dialog_and_leaves_no_orphan(tmp_path: Path) -> None:
    import subprocess

    script = tmp_path / "probe_drop_locked.py"
    script.write_text(
        f"""
import sys
from pathlib import Path
from unittest import mock
import win32file

ROOT = Path({str(PROJECT_ROOT)!r})
sys.path.insert(0, str(ROOT))
import tests.test_pyquaddir_multiselect as ms

loaded = ms.load_pyquaddir_symbols(ROOT / "pyquaddir.py")
prof_dir = Path({str(tmp_path / "profile")!r})
prof_dir.mkdir(parents=True, exist_ok=True)
loaded["mod"].set_active_profile(profile_dir=str(prof_dir))

src_dir = Path({str(tmp_path / "pane_src")!r})
dst_dir = Path({str(tmp_path / "pane_dst")!r})
src_dir.mkdir(parents=True, exist_ok=True)
dst_dir.mkdir(parents=True, exist_ok=True)
src = src_dir / "active.docx"
src.write_bytes(b"locked-docx")
dst = dst_dir / "active.docx"

with mock.patch("pyquaddir_addons.install_pyquaddir_addons", return_value=None):
    win = loaded["qt"]["QDirMainWindow"]()
    win.panes[0].current_tab()._enter_directory(str(src_dir), False)
    dst_tab = win.panes[1].current_tab()
    dst_tab._enter_directory(str(dst_dir), False)

    ms._QMessageBox.warnings.clear()
    h = win32file.CreateFile(
        str(src),
        win32file.GENERIC_READ | win32file.GENERIC_WRITE,
        win32file.FILE_SHARE_READ,
        None,
        win32file.OPEN_EXISTING,
        0,
        None,
    )
    try:
        dst_tab._on_files_dropped(
            [str(src)],
            str(dst_dir),
            ms._QtNamespace.KeyboardModifier.ShiftModifier,
        )
    finally:
        win32file.CloseHandle(h)

assert src.exists(), "source must remain intact"
assert not dst.exists(), "destination must not contain orphan copy"
assert len(ms._QMessageBox.warnings) == 1, ms._QMessageBox.warnings
title, text = ms._QMessageBox.warnings[0]
assert "이동 실패" in title, title
assert "열려 있어 잠겨 있습니다" in text, text
print("DROP_LOCKED_OK")
""",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [sys.executable, "-B", str(script)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "DROP_LOCKED_OK" in proc.stdout


@pytest.mark.skipif(os.name != "nt", reason="Windows file sharing lock required")
def test_transfers_queue_shows_warning_on_locked_file_failure(tmp_path: Path) -> None:
    from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget

    app = QApplication.instance() or QApplication([])
    src_dir = tmp_path / "qsrc"
    dst_dir = tmp_path / "qdst"
    src_dir.mkdir()
    dst_dir.mkdir()
    src = src_dir / "open_deck.pptx"
    src.write_bytes(b"deck-bytes")

    status_messages: list[str] = []

    class _SyncJobs:
        def start(self, _owner, _kind, work, _progress, finish, error):
            try:
                res = work(type("_S", (), {"is_set": staticmethod(lambda: False)})(), lambda *_a: None)
            except Exception as exc:
                error(str(exc))
            else:
                finish(res)

    class _FakeWin(QWidget):
        def __init__(self):
            super().__init__()
            self.clipboard_paths = []
            self.clipboard_mode = "copy"
            self.jobs = _SyncJobs()

        def refresh_all_panes(self):
            pass

        def show_status_message(self, msg: str, *_a):
            status_messages.append(msg)

    win = _FakeWin()
    dialog = Transfers(win)
    warnings: list[tuple[str, str]] = []

    def _capture_warn(_parent, title, text):
        warnings.append((title, text))

    handle = _open_exclusive_handle(src)
    try:
        with patch.object(QMessageBox, "warning", side_effect=_capture_warn):
            dialog.enqueue([src], dst_dir, "move")
        app.processEvents()
    finally:
        _close_handle(handle)

    assert src.exists()
    assert not (dst_dir / src.name).exists()
    assert len(warnings) == 1
    assert "열려 있어 잠겨 있습니다" in warnings[0][1]
    assert any("1건 실패" in m for m in status_messages)
    assert not any("처리가 끝났습니다" in m for m in status_messages)
    dialog.close()
    win.close()
