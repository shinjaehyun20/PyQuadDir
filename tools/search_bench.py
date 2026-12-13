"""Exercise the real result tab, event loop, cross-pane reveal and cancellation."""
import os
import sys
import tempfile
import json
import traceback
from pathlib import Path
from time import perf_counter as clock, sleep

os.environ["QT_QPA_PLATFORM"] = "offscreen"
repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo))
import pyquaddir as q
from PyQt6.QtWidgets import QApplication, QDialog, QComboBox
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtTest import QTest
from pyquaddir_search import start
from pyquaddir_menu_selftest import wait_for_jobs

root = Path(tempfile.gettempdir()) / "pq-search"
tree = root / "tree"
content = root / "content"
for i in range(100):
    folder = tree / f"branch{i:03}"
    folder.mkdir(parents=True, exist_ok=True)
    if len(list(folder.iterdir())) != 1000:
        for n in range(1000):
            (folder / f"file{n:04}.txt").touch()
content.mkdir(parents=True, exist_ok=True)
if len(list(content.iterdir())) != 500:
    for n in range(500):
        (content / f"file{n:04}.txt").write_bytes(b"a" * 999990 + b"needle")

q.set_active_profile(profile_dir=tempfile.mkdtemp())
q.save_app_config({"pane_tabs": [[str(tree)], [str(root)], [str(root)], [str(root)]],
                   "window_geometry": [0, 0, 1440, 900, False]})
original = QApplication.exec
errors = []


def exercise():
    app = QApplication.instance()
    win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
    pane = win.panes[0]
    win._set_active_pane(0)
    data = {}
    try:
        wait_for_jobs(win)
        def accept():
            dialog = app.activeModalWidget()
            if isinstance(dialog, QDialog):
                combo = dialog.findChild(QComboBox, "search_name")
                combo.setEditText("file0001")
                QTest.keyClick(combo, Qt.Key.Key_Return)
        QTimer.singleShot(60, accept)
        QTimer.singleShot(800, lambda: app.activeModalWidget() and app.activeModalWidget().reject())
        QTest.keyClick(win, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        page = pane.tab_widget.currentWidget()
        assert hasattr(page, "model"), "Ctrl+F did not open a result tab"
        wait_for_jobs(win)
        assert len(page.model.paths) == 100
        controller = win._addons_controller
        controller._apply_radar_result("radar:0", str(tree), {"total_changed": 1})
        assert controller.toggle_tab_lock_in_pane(pane) is None
        wait_for_jobs(win)
        page.view.setFocus()
        QTest.keyClick(page.view, Qt.Key.Key_F3)
        assert page.view.currentIndex().row() == 1
        QTest.keyClick(page.view, Qt.Key.Key_F3, Qt.KeyboardModifier.ShiftModifier)
        assert page.view.currentIndex().row() == 0
        QTest.keyClick(page.view, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        wait_for_jobs(win)
        assert list(map(Path, win.panes[1].current_tab().selected_file_paths())) == [Path(page.model.paths[0])], (win.panes[1].current_tab().selected_file_paths(), page.model.paths[0], win.active_pane_index,win.panes[1].tab_widget.count())
        win._set_active_pane(0)
        QTest.keyClick(page.view, Qt.Key.Key_Return)
        wait_for_jobs(win)
        assert list(map(Path, pane.current_tab().selected_file_paths())) == [Path(page.model.paths[0])]
        win._set_active_pane(0)
        for key, directory, opts, expected in [
            ("name", tree, {"name": "file"}, 100000),
            ("content", content, {"content": "needle"}, 500),
            ("cancel", tree, {"name": "file"}, None),
        ]:
            t = clock()
            page = start(win, pane, str(directory), [], opts, vars(q))
            tick, gaps, first = t, [], None
            while page.running:
                app.processEvents()
                gaps.append((clock() - tick) * 1000)
                tick = clock()
                if first is None and page.model.paths:
                    page.view.viewport().repaint()
                    first = (clock() - t) * 1000
                    if key == "cancel":
                        begin = clock()
                        QTest.keyClick(page.view, Qt.Key.Key_Escape)
                        app.processEvents()
                        assert not page.running
                        data["cancel_ms"] = round((clock() - begin) * 1000, 2)
                assert clock() - t < 60
                sleep(.001)
            if expected:
                assert len(page.model.paths) == expected, (key, len(page.model.paths), page.summary)
                data[key] = dict(first_ms=round(first, 2), total_ms=round((clock()-t)*1000, 2),
                                 count=expected, max_gap_ms=round(max(gaps), 2),
                                 over_16_67_ms=sum(g > 1000 / 60 for g in gaps))
        print(data)
        (repo / "docs/bench/search.json").write_text(json.dumps(data, indent=2))
    except BaseException:
        errors.append(traceback.format_exc())
    finally:
        win.close()
        app.quit()


def hook(app):
    QTimer.singleShot(350, exercise)
    return original()


QApplication.exec = hook
try:
    q.run_pyqt6_app()
except SystemExit:
    if errors:
        raise AssertionError(errors)

