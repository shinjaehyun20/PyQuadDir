"""Exercise context dispatch and destination choices through both Qt file views."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def run_qt_check(directory):
    sys.path.insert(0, str(ROOT))
    import pyquaddir
    from PyQt6.QtCore import QPoint, QTimer, Qt
    from PyQt6.QtGui import QContextMenuEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QMainWindow, QMenu, QMessageBox

    paths = [directory / group / "documents" for group in ("current", "second", "third", "fourth")]
    for path in paths:
        path.mkdir(parents=True)
    item = paths[0] / "sample.txt"
    item.touch()
    profile = directory / "profile"
    pyquaddir.set_active_profile(profile_dir=str(profile))
    pyquaddir.save_app_config({"layout_mode": "quad", "pane_tabs": [[str(p)] for p in paths]}, engine="qt")
    event_loop = QApplication.exec

    def inspect():
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if isinstance(w, QMainWindow) and w.isVisible())
        try:
            win.resize(1400, 900)
            win.set_layout_mode("quad")
            app.processEvents()
            tab = win.panes[0].current_tab()
            for mode, view in (("details", tab.table), ("large_icons", tab.icon_list)):
                tab.set_view_mode(mode)
                from pyquaddir_menu_selftest import wait_for_jobs
                wait_for_jobs(win)
                assert tab.select_specific_file(str(item))
                seen = []
                with patch.object(tab, "_show_context_menu", side_effect=lambda p: seen.append(p)):
                    for reason in (QContextMenuEvent.Reason.Mouse, QContextMenuEvent.Reason.Keyboard):
                        origin = QPoint(7, 11)
                        event = QContextMenuEvent(reason, origin, view.viewport().mapToGlobal(origin))
                        QApplication.sendEvent(view.viewport(), event)
                        expected = origin if reason == QContextMenuEvent.Reason.Mouse else view.visualRect(view.currentIndex()).center()
                        assert seen.pop() == expected, (mode, reason)
                    QTest.keyClick(view, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
                    QTest.keyClick(view, Qt.Key.Key_Menu)
                    assert seen == [view.visualRect(view.currentIndex()).center()] * 2, (mode, seen)
                menu = tab._build_context_menu()
                labels = [act.text() for act in menu.actions() if not act.isSeparator()]
                assert labels[0].startswith("열기") and "새로 만들기" in labels and "더 보기" in labels
                assert any(text.startswith("영구 삭제") for text in labels)
                sub = next(a.menu() for a in menu.actions() if a.text() == "다른 패널로 복사")
                choices = [action.text() for action in sub.actions()]
                assert len(choices) == 3
                for dest, label in zip(paths[1:], choices):
                    assert str(dest) in label, (dest, label)
                # Actual destination command operates on its source snapshot.
                tab.table.clearSelection()
                tab.icon_list.clearSelection()
                if mode == "details":
                    sub.actions()[0].trigger()
                    assert (paths[1] / item.name).is_file()
                menu.deleteLater()

            # A second spelling of the current folder must not appear as a destination.
            identity = pyquaddir._transfer_identity
            def alternate_name(path):
                if path == paths[1]:
                    return identity(paths[0])
                if path == paths[3]:
                    raise PermissionError("Unavailable test folder")
                return identity(path)
            with patch.object(pyquaddir, "_transfer_identity", side_effect=alternate_name):
                assert [Path(p) for _, p in tab._panel_destinations()] == [paths[2]]

            # Equal file IDs also protect an existing destination reached from a different folder.
            # Model a filesystem alias without changing links or volume mappings on the host.
            other_name = paths[1] / item.name
            def equivalent_file(path):
                return identity(item) if path == other_name else identity(path)
            with patch.object(pyquaddir, "_transfer_identity", side_effect=equivalent_file):
                tab._transfer_to_pane([str(item)], str(paths[1]), "move")
                assert item.exists() and other_name.exists()
                tab._transfer_to_pane([str(item)], str(paths[1]), "copy")
                assert (paths[1] / "sample - 복사본.txt").is_file()

            waiting = []
            def changed_destination(path):
                if waiting and path == other_name:
                    raise PermissionError("Destination became unavailable")
                return identity(path)
            with (patch.object(pyquaddir, "_transfer_identity", side_effect=changed_destination),
                  patch.object(QMessageBox, "exec", lambda box: waiting.append(box)),
                  patch.object(QMessageBox, "clickedButton", lambda box: next(
                      b for b in box.buttons() if box.buttonRole(b) == QMessageBox.ButtonRole.DestructiveRole)),
                  patch.object(QMessageBox, "warning") as warning,
                  patch.object(pyquaddir, "safe_delete_path") as remove):
                tab._transfer_to_pane([str(item)], str(paths[1]), "copy")
                assert waiting
                warning.assert_called_once()
                remove.assert_not_called()

            win.panes[1].current_tab().navigate_to(str(paths[0]))
            assert len(tab._panel_destinations()) == 2
            win.set_layout_mode("2h")
            assert tab._panel_destinations() == []
            wait_for_jobs(win)
            assert tab.select_specific_file(str(item))
            menu = tab._build_context_menu()
            assert not any("다른 패널" in a.text() for a in menu.actions())
            menu.deleteLater()
            win.set_layout_mode("single")
            assert tab._panel_destinations() == []
            result = 0
        except BaseException:
            traceback.print_exc()
            result = 1
        win.close()
        app.exit(result)

    def run():
        QTimer.singleShot(200, inspect)
        return event_loop()

    with patch.object(QApplication, "exec", staticmethod(run)):
        pyquaddir.main(["--profile-dir", str(profile), "--engine", "qt"])


class ContextActionsTest(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("PyQt6"), "Requires real PyQt6")
    def test_dispatch_and_transfer_destinations(self):
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", TMP=folder, TEMP=folder, TMPDIR=folder,
                       QDIR_PROFILE_DIR=str(Path(folder) / "profile"), PYTHONDONTWRITEBYTECODE="1")
            subprocess.run([sys.executable, "-B", __file__, "--exercise", folder], cwd=ROOT,
                           env=env, check=True, timeout=45)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--exercise":
        run_qt_check(Path(sys.argv[2]))
    else:
        unittest.main()
