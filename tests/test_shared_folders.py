"""Shared folder selection uses the local Drive mount, never web credentials."""
import os
from pathlib import Path
from threading import Event

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QMainWindow

import pyquaddir_shared as shared
from pyquaddir_jobs import Jobs
from pyquaddir_menu_selftest import wait_for_jobs


def test_shallow_folder_names_and_distinct_paths(tmp_path, monkeypatch):
    index = tmp_path / shared.INDEX
    first, second = (index / key / "업무" for key in ("id-one", "id-two"))
    (first / "내부 폴더").mkdir(parents=True)
    second.mkdir(parents=True)
    (index / "id-two" / "문서.txt").touch()
    (index / "id-three").mkdir()
    (index / "file").touch()
    monkeypatch.setattr(shared, "mount_indexes", lambda: [index, tmp_path / "missing"])
    folders, mounted, skipped = shared.discover(Event(), None)
    assert folders == [first, second]
    assert (mounted, skipped) == (1, 0)


def test_display_only_changes_drive_target_paths():
    assert shared.display_path(r"G:\.shortcut-targets-by-id\opaque\폴더\업무") == "공유 문서함  ›  폴더  ›  업무"
    assert shared.display_path("H:/.shortcut-targets-by-id/hidden/한글") == "공유 문서함  ›  한글"
    for path in (r"G:\일반\파일", r"C:\일반\.shortcut-targets-by-id\key\폴더",
                 r"G:\.shortcut-targets-by-id\opaque\..\일반", r"\\nas\share\id\폴더"):
        assert shared.display_path(path) == path


def test_id_levels_and_duplicate_tabs():
    root = r"G:\.shortcut-targets-by-id"
    assert shared.is_index_path(root)
    assert shared.is_index_path(root + r"\target1")
    peers = [root + r"\target1\개발", root + r"\target2\개발"]
    assert not shared.is_index_path(peers[0])
    assert [shared.shared_tab_label(p, peers) for p in reversed(peers)] == ["개발 (공유 2)", "개발 (공유 1)"]
    assert shared.shared_tab_label(r"D:\일반\개발", peers) is None


def test_cancel_and_partial_access(tmp_path, monkeypatch):
    index = tmp_path / shared.INDEX
    good = index / "id-one" / "유지"
    good.mkdir(parents=True)
    denied = index / "id-two"
    denied.mkdir()
    monkeypatch.setattr(shared, "mount_indexes", lambda: [index])
    scan = shared.os.scandir
    def reader(path):
        if Path(path) == denied:
            raise PermissionError("denied")
        return scan(path)
    monkeypatch.setattr(shared.os, "scandir", reader)
    stop = Event()
    assert shared.discover(stop, None) == ([good], 1, 1)
    stop.set()
    assert shared.discover(stop, None) is None


def test_refresh_unavailable_folder_and_cancel(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = QMainWindow()
    window.jobs = Jobs(window)
    window.active_pane = lambda: None
    window.dark_mode = False
    index = tmp_path / shared.INDEX
    monkeypatch.setattr(shared, "mount_indexes", lambda: [index])
    dialog = shared.SharedFolders(window)
    dialog.open()
    try:
        wait_for_jobs(window)
        assert "연결" in dialog.status.text()
        assert not dialog.open_here.isEnabled()
        index.mkdir()
        dialog.reload_button.click()
        wait_for_jobs(window)
        assert "표시할 폴더" in dialog.status.text()
        live = index / "key" / "설계 자료"
        live.mkdir(parents=True)
        dialog.reload_button.click()
        wait_for_jobs(window)
        dialog.query.setText("없음")
        assert not dialog.new_tab.isEnabled() and dialog.listing.currentRow() == -1
        dialog.query.setText("설계")
        assert dialog.new_tab.isEnabled()
        live.rmdir()
        dialog.open_here.click()
        wait_for_jobs(window)
        assert dialog.isVisible() and "열 수 없" in dialog.status.text()
        dialog.reload_button.click()
        dialog.reject()
        assert not window.jobs.active
    finally:
        window.jobs.shutdown()
        window.close()
        app.processEvents()
