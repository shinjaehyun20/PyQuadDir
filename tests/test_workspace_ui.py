"""Exercise workspace menus in real offscreen Qt processes using an isolated profile."""

import importlib
import importlib.util
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest


ROOT = Path(__file__).resolve().parents[1]


def probe(module, phase, folder):
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtGui import QFontDatabase
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu

    sys.path.insert(0, str(ROOT))
    explorer = importlib.import_module(module)
    profile = folder / "profile"
    data = folder / "data"
    if phase == "write":
        profile.mkdir()
        data.mkdir()
        (data / "하위").mkdir()
        (profile / ".qdir_session.json").write_text(json.dumps({
            "pane_tabs": [[str(data)]] * 4,
            "window_geometry": [10, 10, 1420, 900, False],
            "existing_preference": "유지",
        }), encoding="utf-8", newline="\n")

    original_exec = QApplication.exec
    errors = []

    def run():
        app = QApplication.instance()
        try:
            assert app.platformName() == "offscreen"
            for name in ("malgun.ttf", "malgunbd.ttf", "seguiemj.ttf"):
                font = Path(os.environ.get("QT_QPA_FONTDIR", ".")) / name
                if font.is_file():
                    QFontDatabase.addApplicationFont(str(font))
            win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
            pane = win.panes[2]
            ui = win.workspace_ui
            button = ui.header_buttons[2]
            tabs = pane.tab_widget
            bar = tabs.tabBar()

            def select_menu(text, *, value=None, context_tab=None):
                def accept():
                    dialog = app.activeModalWidget()
                    try:
                        assert isinstance(dialog, QInputDialog)
                        edit = dialog.findChild(QLineEdit)
                        edit.setText(value)
                        QTest.keyClick(edit, Qt.Key.Key_Return)
                    except BaseException:
                        errors.append(traceback.format_exc())
                        if dialog:
                            dialog.reject()

                def choose():
                    menu = app.activePopupWidget()
                    try:
                        assert isinstance(menu, QMenu), (text, bar.contextMenuPolicy(), hasattr(win, "_addons_controller"),
                                                         [w.windowTitle() for w in app.topLevelWidgets() if w.isVisible()])
                        action = next(a for a in menu.actions() if text in a.text())
                        assert action.isEnabled()
                        if value is not None:
                            QTimer.singleShot(30, accept)
                        QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())
                    except BaseException:
                        errors.append(traceback.format_exc())
                        if menu:
                            menu.close()

                QTimer.singleShot(50, choose)
                if context_tab is None:
                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                else:
                    pos = bar.tabRect(context_tab).center()
                    # The offscreen plugin does not synthesize a platform context-menu event.
                    bar.customContextMenuRequested.emit(pos)
                QTest.qWait(130)
                assert not errors, errors

            name = "가나다 프로젝트 배포 후보"
            if phase == "write":
                assert button.text() == "#3 ▾"
                select_menu("패널 이름 바꾸기", value="개발팀")
                assert button.text() == "개발팀 ▾" and pane.pane_title == "개발팀"
                select_menu("현재 탭 이름 바꾸기", value=name)
                page = tabs.currentWidget()
                QTest.mouseClick(pane.btn_new_tab, Qt.MouseButton.LeftButton)
                assert tabs.count() == 2 and tabs.currentWidget() is not page
                gc.collect()
                select_menu("현재 탭 이름 바꾸기", value="운영")
                select_menu("이 탭 이름 바꾸기", value=name + " 2", context_tab=0)
                assert tabs.tabToolTip(0).startswith(name + " 2")
                assert "운영" in tabs.tabText(1)
                select_menu("이 탭 잠금", context_tab=0)
                assert "[잠금]" in tabs.tabText(0) and name in tabs.tabText(0)
                tabs.tabCloseRequested.emit(0)
                assert tabs.count() == 2
                select_menu("탭 잠금 해제", context_tab=0)
                width = bar.tabRect(0).width()
                select_menu("탭 작게 표시")
                assert bar.tabRect(0).width() < width, (width, bar.tabRect(0))
                bar.moveTab(0, 1)
                assert tabs.widget(1) is page and name in tabs.tabToolTip(1)
                disk = json.loads((profile / ".qdir_session.json").read_text(encoding="utf-8"))
                assert [t["name"] for t in disk["workspace_ui"]["panes"][2]["tabs"]] == ["운영", name + " 2"]
                page.navigate_to(str(data / "하위"), record_history=True)
                assert name in tabs.tabToolTip(1)
                page.navigate_to(str(data), record_history=True)
                for _ in range(9):
                    QTest.mouseClick(pane.btn_new_tab, Qt.MouseButton.LeftButton)
                assert tabs.count() == 11
                ui.header_buttons[2].menu().aboutToShow.emit()
                menu = next(a.menu() for a in button.menu().actions() if a.menu())
                assert len(menu.actions()) == 11
                menu.actions()[1].trigger()
                assert tabs.currentWidget() is page
                assert win.grab().save(str(folder / "compact.png"))
                win.top_splitter.setSizes([390, 860])
                win.bottom_splitter.setSizes([390, 860])
                splitters = [win.main_splitter, win.top_splitter, win.bottom_splitter]
                sizes = [s.sizes() for s in splitters]
                select_menu("이 패널만 보기")
                assert [p.isVisible() for p in win.panes] == [False, False, True, False]
                assert win.current_layout_mode == "quad" and ui.restore_buttons[2].isVisible()
                assert win.grab().save(str(folder / "focus.png"))
                QTest.mouseClick(ui.restore_buttons[2], Qt.MouseButton.LeftButton)
                QTest.qWait(50)
                assert all(p.isVisible() for p in win.panes)
                restored = [s.sizes() for s in splitters]
                assert all(abs(a - b) <= 2 for after, before in zip(restored, sizes)
                           for a, b in zip(after, before)), (restored, sizes)
                select_menu("이 패널만 보기")
                win.set_layout_mode("2h")
                assert ui.focus_state is None and win.panes[0].isVisible() and win.panes[1].isVisible()
                win.set_layout_mode("quad")
                tabs.tabCloseRequested.emit(10)
                assert tabs.count() == 10
                select_menu("이 패널만 보기")
            else:
                assert button.text() == "개발팀 ▾" and len(ui.compact) == 1 and 2 in ui.compact
                assert tabs.count() == 10 and tabs.currentIndex() == 1
                assert "운영" in tabs.tabText(0) and name + " 2" in tabs.tabToolTip(1)
                assert all(p.isVisible() for p in win.panes) and win.current_layout_mode == "quad"
                assert win.grab().save(str(folder / "reopen.png"))
                select_menu("탭 작게 표시")
                assert name + " 2" in tabs.tabText(1)
                select_menu("현재 탭 이름 바꾸기", value="")
                assert "data" in tabs.tabText(1)
                select_menu("패널 이름 바꾸기", value="")
                assert button.text() == "#3 ▾"
            if phase == "read":
                popup = win.createPopupMenu()
                assert not any("스위처" in a.text() for a in popup.actions())
                assert not hasattr(win, "mobile_switcher_tb")
                win.resize(1440, 830)
                next(a for a in win.layout_menu.actions() if "가로 한 줄" in a.text()).trigger()
                QTest.qWait(100)
                splitter = win.main_splitter
                assert splitter.orientation() == Qt.Orientation.Horizontal
                assert [splitter.widget(i) for i in range(splitter.count())] == win.panes
                assert max(splitter.sizes()) - min(splitter.sizes()) <= 1
                splitter.moveSplitter(460, 1)
                QTest.qWait(60)
                widths = splitter.sizes()
                assert widths[0] > widths[1] + 90, widths
                for panel in win.panes:
                    t = panel.current_tab()
                    assert t.filter_edit.geometry().right() < t.width()
                    assert t.address_edit.geometry().right() < t.filter_edit.x()
                ui._focus(pane)
                ui.restore_focus()
                win.set_layout_mode("quad")
                win.set_layout_mode("4h")
                QTest.qWait(70)
                assert splitter.sizes() == widths, (widths, splitter.sizes())
                win.resize(895, 600)
                win.toggle_inspector_pane("details", True)
                QTest.qWait(70)
                assert win.inspector_pane.isVisible() and not splitter.isVisible()
                win.close_inspector_pane()
                assert splitter.isVisible()
                for width, label, visible in ((360, "#4", [3]), (780, "#1 · #2", [0, 1])):
                    win.resize(width, 520)
                    QTest.qWait(80)
                    header = ui.header_buttons[win.active_pane_index].menu()
                    header.aboutToShow.emit()
                    next(a for a in header.actions() if a.text().startswith(label)).trigger()
                    assert [i for i, panel in enumerate(win.panes) if panel.isVisible()] == visible
                win.resize(1440, 830)
                QTest.qWait(80)
                assert win.current_layout_mode == "4h" and splitter.sizes() == widths
                win.equalize_splitters()
                assert max(splitter.sizes()) - min(splitter.sizes()) <= 1
                win.set_layout_mode("quad")
            win.close()
            saved = json.loads((profile / ".qdir_session.json").read_text(encoding="utf-8"))
            assert saved["existing_preference"] == "유지" and saved["layout_mode"] == "quad"
            (folder / (phase + ".json")).write_text(json.dumps(saved["workspace_ui"], ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        except BaseException:
            errors.append(traceback.format_exc())
        finally:
            app.quit()

    def exec_with_probe(app):
        QTimer.singleShot(350, run)
        return original_exec()

    QApplication.exec = exec_with_probe
    try:
        explorer.main(["--engine", "qt", "--profile-dir", str(profile)])
    except SystemExit as exc:
        assert exc.code in (0, None), exc.code
    assert not errors, errors


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "PyQt6 required for the workspace UI")
class WorkspaceRegression(unittest.TestCase):
    def test_names_compact_tabs_focus_restore_and_restart(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        if sys.platform == "win32":
            env.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))
        for module in ("pyquaddir", "q_dir"):
            with self.subTest(module=module), tempfile.TemporaryDirectory(prefix="workspace_") as tmp:
                for phase in ("write", "read"):
                    subprocess.run([sys.executable, "-B", __file__, "--probe", module, phase, tmp],
                                   env=env, cwd=ROOT, check=True, timeout=45)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        probe(sys.argv[2], sys.argv[3], Path(sys.argv[4]))
    else:
        unittest.main()
