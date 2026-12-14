from pathlib import Path
import os
import subprocess
from threading import Event

from pyquaddir import read_text_file_smart
from pyquaddir_search import search
from pyquaddir_xray_diff import SnapshotStore


def run(folder, selected=(), **options):
    rows = []
    search(str(folder), selected, options, read_text_file_smart, {".txt"}, Event(),
           lambda message: rows.extend(Path(p) for p in message[0]))
    return rows


def test_scope_and_content(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    file = sub / "한글.TXT"
    file.write_bytes("본문 검색".encode("cp949"))
    (tmp_path / "other.bin").write_bytes(file.read_bytes())
    assert not run(tmp_path, scope=0, content="본문")
    assert run(tmp_path, content="검색", name="글", extension=".txt") == [file]
    assert run(tmp_path, [str(sub)], scope=2) == [file]
    assert not run(tmp_path, [str(file)], scope=2, minimum=100)
    assert not run(tmp_path, until="2000-01-01")


def test_exclusions_and_junction(tmp_path):
    root = tmp_path / "tree"
    excluded = root / ".git"
    excluded.mkdir(parents=True)
    target = tmp_path / "outside"
    target.mkdir()
    (target / "ignore.txt").touch()
    (excluded / "hidden.txt").touch()
    link = root / "linked"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True)
    else:
        link.symlink_to(target, target_is_directory=True)
    assert not run(root, hidden=True)
    assert run(root, exclude="", hidden=True) == [excluded / "hidden.txt"]


def test_snapshot_same_mtime_and_size(tmp_path):
    path = tmp_path / "folder"
    path.mkdir()
    file = path / "value.txt"
    file.write_text("old")
    st = file.stat()
    store = SnapshotStore(tmp_path / "baseline")
    store.save_snapshot(path)
    file.write_text("new")
    os.utime(file, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert store.compare_directory(path)["total_changed"] == 1


def test_readme_shortcuts():
    from pyquaddir_controls import KEYS
    text = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf8")
    for keys, action in KEYS:
        assert f"| {keys} | {action} |" in text


def test_missing_runtime_consent():
    import ctypes
    import webbrowser
    from unittest.mock import patch, Mock
    import msvc_runtime_policy as policy
    dll = Mock()
    with (patch.object(ctypes, "windll", dll, create=True),
          patch.object(policy, "runtime_available", return_value=False),
          patch.object(webbrowser, "open") as open_url):
        dll.user32.MessageBoxW.return_value = 7
        assert not policy.check_runtime()
        open_url.assert_not_called()
        dll.user32.MessageBoxW.return_value = 6
        assert not policy.check_runtime()
        open_url.assert_called_once_with("https://aka.ms/vc14/vc_redist.x64.exe")


def test_cancelled_snapshot_does_not_replace_baseline(tmp_path):
    from concurrent.futures import CancelledError
    import pytest
    folder = tmp_path / "data"
    folder.mkdir()
    path = folder / "note.txt"
    path.write_text("first")
    store = SnapshotStore(tmp_path / "snapshots")
    store.save_snapshot(folder)
    path.write_text("other")
    stop = Event()
    with pytest.raises(CancelledError):
        store.save_snapshot(folder, cancel_event=stop, progress=lambda *_: stop.set())
    assert store.compare_directory(folder)["total_changed"] == 1


def test_two_tabs_do_not_remove_snapshot_during_save(tmp_path):
    from concurrent.futures import Future
    from types import SimpleNamespace
    from unittest.mock import Mock
    from pyquaddir_addons import PyQuadDirAddonController
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "note.txt").write_text("old")
    store = SnapshotStore(tmp_path / "snapshots")
    store.save_snapshot(folder)
    pending = Future()
    jobs = SimpleNamespace(start=Mock(return_value=pending))
    controller = PyQuadDirAddonController(SimpleNamespace(jobs=jobs))
    controller.snapshot_store = store
    controller._notify = Mock()
    controller.schedule_tab_radar_scan = Mock()
    controller._refresh_tab_preserving_view_state = Mock()
    tab = SimpleNamespace(current_path=str(folder))
    controller._active_tab = lambda: tab
    controller.save_current_directory_snapshot()
    write = jobs.start.call_args.args[2]
    tab = SimpleNamespace(current_path=str(folder) + os.sep + ".")
    removed = controller.delete_current_directory_snapshot()
    controller.save_current_directory_snapshot()
    pending.set_result(write(Event(), lambda _: None))
    assert not (removed and store.has_snapshot(folder)), "deleted snapshot reappeared"
    assert not removed and jobs.start.call_count == 1
    assert controller.delete_current_directory_snapshot()
    assert not store.has_snapshot(folder)
