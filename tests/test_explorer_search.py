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


def test_dedupe_search_roots_and_multi_tab_scopes(tmp_path):
    from pyquaddir_search import dedupe_search_roots

    a = tmp_path / "A"
    a_sub = a / "sub"
    b = tmp_path / "B"
    for d in (a, a_sub, b):
        d.mkdir(parents=True)
    f_a = a / "target_a.txt"
    f_asub = a_sub / "target_sub.txt"
    f_b = b / "target_b.txt"
    f_a.write_text("alpha")
    f_asub.write_text("alpha sub")
    f_b.write_text("beta")

    merged = dedupe_search_roots([str(a_sub), str(a), str(a), str(b), str(tmp_path / "missing")])
    assert {Path(p) for p in merged} == {a, b}

    # scope=3 (현재 패널 모든 탭) · 중복/상위하위 겹침에도 파일당 1회만 반환
    found_3 = run(a, scope=3, roots=[str(a), str(a_sub), str(b)], name="target")
    assert set(found_3) == {f_a, f_asub, f_b}
    assert len(found_3) == 3

    # scope=4 (전체 패널 모든 탭)
    found_4 = run(a, scope=4, roots=[str(a_sub), str(b), str(a)], name="target")
    assert set(found_4) == {f_a, f_asub, f_b}
    assert len(found_4) == 3


def test_search_prompt_all_panes_scope_qt():
    import sys

    root_dir = Path(__file__).resolve().parents[1]
    probe_code = f"""
import sys
import tempfile
from pathlib import Path

ROOT = Path({str(root_dir)!r})
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

import pyquaddir as mod
import pyquaddir_search as psearch

with tempfile.TemporaryDirectory(prefix="all_pane_search_") as tmp:
    base = Path(tmp)
    d1 = base / "tab1"
    d2 = base / "tab2"
    d3 = base / "pane2_tab1"
    for d in (d1, d2, d3):
        d.mkdir()
    (d1 / "target_1.txt").write_text("1", encoding="utf-8")
    (d2 / "target_2.txt").write_text("2", encoding="utf-8")
    (d3 / "target_3.txt").write_text("3", encoding="utf-8")

    mod.set_active_profile(str(base / "profile"))
    errors = []
    original_exec = QApplication.exec

    def check():
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        try:
            win.show()
            app.processEvents()
            pane0, pane1 = win.panes[0], win.panes[1]
            pane0.tab_widget.widget(0).navigate_to(str(d1), record_history=False)
            pane0.add_new_tab(str(d2))
            pane1.tab_widget.widget(0).navigate_to(str(d3), record_history=False)
            app.processEvents()

            api = {{
                "format_size": mod.format_size_bytes,
                "TEXT_PREVIEW_EXTENSIONS": getattr(mod, "TEXT_PREVIEW_EXTENSIONS", {{".txt"}}),
                "HTML_EXTENSIONS": getattr(mod, "HTML_EXTENSIONS", {{".html"}}),
                "read_text_file_smart": mod.read_text_file_smart,
            }}
            page3 = psearch.start(win, pane0, str(d1), [], {{"scope": 3, "name": "target"}}, api)
            page4 = psearch.start(win, pane0, str(d1), [], {{"scope": 4, "name": "target"}}, api)
            # 백그라운드 작업 완료 대기
            for _ in range(80):
                app.processEvents()
                if not page3.running and not page4.running:
                    break
                import time
                time.sleep(0.05)

            names3 = {{Path(r[0]).name for r in page3.model.paths}}
            names4 = {{Path(r[0]).name for r in page4.model.paths}}
            assert names3 == {{"target_1.txt", "target_2.txt"}}, names3
            assert names4 == {{"target_1.txt", "target_2.txt", "target_3.txt"}}, names4
        except Exception as exc:
            errors.append(repr(exc))
        finally:
            win.close()
            app.quit()

    def patched_exec():
        QTimer.singleShot(120, check)
        return original_exec()

    QApplication.exec = staticmethod(patched_exec)
    mod.run_pyqt6_app()
    assert not errors, errors
"""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["QDIR_NO_AUTO_INSTALL"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", probe_code],
        cwd=str(root_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
