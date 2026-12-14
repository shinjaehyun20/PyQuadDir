"""Exercise named workspaces with real Qt widgets and disposable profiles."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def probe(folder, phase):
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox
    from PyQt6.QtGui import QFontDatabase
    sys.path.insert(0, str(ROOT))
    import pyquaddir as app
    from pyquaddir_menu_selftest import wait_for_jobs

    profile = folder / "profile"
    folders = [folder / name for name in ("기획", "디자인", "개발", "검수", "주간 보고")]
    app.set_active_profile(profile_dir=str(profile))
    if phase == "write":
        for d in folders:
            d.mkdir()
        app.save_app_config({"pane_tabs": [[str(d)] for d in folders[:4]],
                             "window_geometry": [10, 10, 1440, 780, False], "other_setting": 39})
    errors = []
    original_exec = QApplication.exec

    def run():
        a = QApplication.instance()
        win = next(w for w in a.topLevelWidgets() if hasattr(w, "panes"))
        try:
            ctl = win.presets
            menu = next(act.menu() for act in win.layout_menu.actions() if act.text() == "업무 프리셋")
            assert menu is ctl.menu
            def pick(label, parent=None):
                ctl.populate()
                m = menu if not parent else next(act.menu() for act in menu.actions() if act.text() == parent)
                next(act for act in m.actions() if act.text().split("\t")[0] == label).trigger()
                wait_for_jobs(win)
                QTest.qWait(45)

            def save(name):
                def enter():
                    d = a.activeModalWidget()
                    if not isinstance(d, QInputDialog):
                        errors.append(f"Missing name dialog: {d}")
                        if d:
                            d.reject()
                        return
                    d.setTextValue(name)
                    QTest.keyClick(d, Qt.Key.Key_Return)
                QTimer.singleShot(45, enter)
                pick("현재 작업 저장…")

            def snap(label):
                if os.environ.get("PYQUADDIR_EVIDENCE_DIR"):
                    target = Path(os.environ["PYQUADDIR_EVIDENCE_DIR"])
                    target.mkdir(exist_ok=True, parents=True)
                    menu.popup(win.mapToGlobal(win.rect().topLeft()))
                    QTest.qWait(75)
                    assert menu.grab().save(str(target / (label + ".png")))
                    menu.close()

            wait_for_jobs(win)
            pane = win.panes[1]
            if phase == "write":
                win.set_layout_mode("4h")
                QTest.qWait(80)
                win.main_splitter.moveSplitter(460, 1)
                tab = pane.add_new_tab(str(folders[4]))
                tab.set_view_mode("tiles")
                tab.setProperty("workspaceName", "최종본")
                win.workspace_ui.names[1] = "제출"
                win._set_active_pane(1)
                wait_for_jobs(win)
                save("주간 보고")
                saved = ctl.records()["주간 보고"]
                assert saved["sizes"]["main"][0] == 460
                assert saved["panes"][1]["index"] == 1
                assert len(saved["panes"][1]["tabs"]) == 2
                pane.close_tab(1)
                win.set_layout_mode("quad")
                QTest.qWait(80)
                win.main_splitter.moveSplitter(288, 1)
                win.top_splitter.moveSplitter(520, 1)
                win._set_active_pane(3)
                save("자료 검수")
                assert ctl.records()["자료 검수"]["sizes"]["top"][0] == 520
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                    save("주간 보고")
                assert ctl.records()["주간 보고"] == saved
                snap("presets")
            elif phase == "read":
                assert win.current_layout_mode == "quad"
                assert win.top_splitter.sizes()[0] == 520, win.top_splitter.sizes()
                assert win.main_splitter.sizes()[0] == 288
                start = ctl.capture()
                pick("주간 보고")
                assert win.current_layout_mode == "4h" and win.active_pane_index == 1
                assert pane.current_path() == str(folders[4]), pane.current_path()
                assert pane.current_tab().view_mode == "tiles"
                assert pane.current_tab().property("workspaceName") == "최종본"
                assert win.main_splitter.sizes()[0] == 460
                assert ctl.capture() == ctl.records()["주간 보고"], ctl.capture()
                snap("loaded")
                pick("직전 작업으로 돌아가기")
                assert ctl.capture() == start, (ctl.capture(), start)
                with patch.object(QMessageBox, "warning") as warning:
                    controller = win._addons_controller
                    controller.toggle_tab_lock_in_pane(pane, 0)
                    pick("주간 보고")
                    assert warning.called and ctl.capture() == start
                    controller.toggle_tab_lock_in_pane(pane, 0)
                    warning.reset_mock()
                    folders[4].rmdir()
                    pick("주간 보고")
                    assert warning.called and str(folders[4]) in warning.call_args.args[-1]
                    assert ctl.capture() == start
                    folders[4].mkdir()
                with patch.object(QMessageBox, "warning") as warning:
                    # An exception midway through creating folders must not remove existing tabs.
                    with patch.object(win.panes[2], "add_new_tab", side_effect=OSError("test failure")):
                        pick("주간 보고")
                    assert warning.called and ctl.capture() == start and win.updatesEnabled()
                    warning.reset_mock()
                    with patch.object(ctl, "records", return_value={"손상": {"layout": "unknown"}}):
                        ctl.load("손상")
                    assert warning.called and ctl.capture() == start
                    warning.reset_mock()
                    with patch.object(win, "save_config", return_value=None):
                        save("저장 실패")
                    assert warning.called and "저장 실패" not in ctl.records()
                win.toggle_inspector_pane("details", True)
                with patch.object(win.inspector_pane.doc_editor, "request_leave", return_value=False):
                    pick("주간 보고")
                    assert win.inspector_pane.isVisible()
                win.close_inspector_pane()
                QTest.qWait(75)
                assert ctl.capture() == start
                with patch.object(QInputDialog, "getText", return_value=("승인 & 보관", True)):
                    pick("자료 검수", "이름 바꾸기")
                assert "승인 & 보관" in ctl.records()
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                    pick("승인 && 보관", "삭제")
                assert list(ctl.records()) == ["주간 보고"]
                pick("주간 보고")
                with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                    save("주간 보고")
                assert ctl.records()["주간 보고"] == ctl.capture()
            else:
                assert win.current_layout_mode == "4h"
                assert win.main_splitter.sizes()[0] == 460
                assert ctl.capture() == ctl.records()["주간 보고"]
                assert list(ctl.records()) == ["주간 보고"]
                for mode in ("quad", "2h", "2v", "3_top", "3_left", "single", "4h"):
                    win._set_active_pane(1)
                    win.set_layout_mode(mode)
                    QTest.qWait(35)
                    if mode != "single":
                        win.main_splitter.moveSplitter(360, 1)
                    if mode in ("3_top", "3_left"):
                        win.bottom_splitter.moveSplitter(265, 1)
                    save(mode)
                    expected = ctl.capture()
                    win.set_layout_mode("quad" if mode != "quad" else "single")
                    pick(mode)
                    assert ctl.capture() == expected, (mode, ctl.capture(), expected)
                before = ctl.capture()
                ctl.load("quad")
                win.cancel_current()
                wait_for_jobs(win)
                assert ctl.capture() == before
                win.resize(780, 520)
                QTest.qWait(60)
                pick("주간 보고")
                assert win.current_layout_mode == "2h"
                win.resize(1440, 780)
                QTest.qWait(60)
                assert win.current_layout_mode == "4h" and win.main_splitter.sizes()[0] == 460

            win.close()
            assert json.loads((profile / ".qdir_session.json").read_text(encoding="utf8"))["other_setting"] == 39
        except BaseException:
            errors.append(traceback.format_exc())
        finally:
            a.quit()

    def execute(a):
        for font in ("malgun", "malgunbd", "segoeui"):
            path = Path(os.environ.get("WINDIR", ".")) / "Fonts" / (font + ".ttf")
            if path.is_file():
                QFontDatabase.addApplicationFont(str(path))
        QTimer.singleShot(350, run)
        return original_exec()
    QApplication.exec = execute
    try:
        app.run_pyqt6_app()
    except SystemExit as exc:
        assert exc.code in (0, None)
    assert not errors, errors


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "Qt required")
class PresetTests(unittest.TestCase):
    def test_named_workspaces_on_restart(self):
        with tempfile.TemporaryDirectory(prefix="presets-") as root:
            for phase in ("write", "read", "check"):
                run = subprocess.run([sys.executable, "-B", __file__, phase, root], cwd=ROOT,
                                     env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                                     capture_output=True, text=True, timeout=45)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        probe(Path(sys.argv[2]), sys.argv[1])
    else:
        unittest.main()
