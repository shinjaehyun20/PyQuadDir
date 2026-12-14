"""Check the default Qt shell across two launches without touching the user profile."""
import os
from pathlib import Path
import subprocess
import sys
import traceback


def test_work_session(tmp_path):
    for phase in ("save", "restore"):
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), phase, str(tmp_path)],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONUTF8="1",
                     QDIR_PROFILE_DIR=str(tmp_path/"profile")),
            capture_output=True, text=True, timeout=50)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "Traceback" not in result.stderr and "verified " + phase in result.stdout


def probe(phase, root):
    sys.path.insert(0, str(Path.cwd()))
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtGui import QPdfWriter, QPainter
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from pyquaddir_menu_selftest import wait_for_jobs
    from pyquaddir_review import Collections
    import pyquaddir as app

    data, other = root/"자료", root/"비교"
    pdf, first, last = data/"test.pdf", data/"공통_v0.09.md", data/"공통_v0.10.md"
    app.set_active_profile(profile_dir=str(root/"profile"))
    if phase == "save":
        for d in (data, other):
            (d/"하위").mkdir(parents=True)
        for i in range(70):
            (data/f"record-{i}.txt").touch()
        first.write_bytes(b"before")
        last.write_bytes(b"after")
        app.save_app_config({"pane_tabs": [[str(data)], [str(other)]] * 2}, engine="qt")

    def inspect():
        qt = QApplication.instance()
        win = next(x for x in qt.topLevelWidgets() if hasattr(x, "panes"))
        def wait():
            wait_for_jobs(win, 15)
            QTest.qWait(95)
            wait_for_jobs(win, 15)
        try:
            assert qt.platformName() == "offscreen"
            wait()
            work = win.file_work
            pane = win.panes[0]
            tab = pane.current_tab()
            peer = win.panes[1].current_tab()
            inspector = win.inspector_pane
            if phase == "save":
                writer = QPdfWriter(str(pdf))
                painter = QPainter(writer)
                for i in range(4):
                    if i:
                        writer.newPage()
                    painter.drawText(400, 400, str(i+1))
                painter.end()
                del writer
                work.link(tab, peer)
                tab.navigate_to(str(data/"하위"))
                wait()
                assert Path(peer.current_path) == other/"하위"
                peer.go_up()
                wait()
                assert Path(tab.current_path) == data
                work.unlink()
                work.detach(pane, tab)
                floating = next(iter(work.detached))
                wait()
                assert tab.isVisible() and tab.stack.currentWidget().isVisible()
                assert tab.select_specific_file(str(first))
                from PyQt6.QtWidgets import QPushButton
                floating.findChild(QPushButton, "ReturnDetachedTab").click()
                wait()
                assert pane.current_tab() is tab and tab.isVisible() and not work.detached
                assert [Path(p) for p in tab.selected_file_paths()] == [first]
                work.detach(pane, tab)
                next(iter(work.detached)).close()
                wait()
                assert pane.current_tab() is tab and pane.tab_widget.count() == 1
                win._set_active_pane(0)
                last_pane = win.panes[3]
                last_tab = last_pane.current_tab()
                work.detach(last_pane, last_tab)
                extra = last_pane.current_tab()
                extra.setProperty("workspaceName", "추가 작업")
                win.set_layout_mode("2h")
                win._set_active_pane(0)
                next(iter(work.detached)).close()
                wait()
                assert win.active_pane() is pane and last_pane.current_tab() is last_tab
                assert last_pane.tab_widget.indexOf(extra) >= 0
                win.set_layout_mode("quad")
                last_pane.close_tab(last_pane.tab_widget.indexOf(extra))
                work.pin_delivery(win.panes[1])
                work.add([first, last])
                work.tag([str(first)], "검토")
                work.recent(last)
                work.save_search("공통", data, [], dict(scope=1, name="공통"))
                wait()
                versions = Collections(work, 1)
                versions.show()
                wait()
                versions.tree.setCurrentItem(versions.tree.topLevelItem(0).child(1))
                versions.mark("approved")
                versions.reject()
                tab.select_specific_file(str(first))
                QTest.keyClick(tab.table, Qt.Key.Key_Space)
                wait()
                inspector.pin.click()
                tab.select_specific_file(str(last))
                wait()
                assert inspector.current_target_path == str(first)
                inspector.pin.click()
                wait()
                assert inspector.current_target_path == str(last)
                inspector.inspect_path(str(pdf))
                wait()
                inspector.rich.page.setValue(3)
                wait()
                win.close_inspector_pane()
                wait()
                assert tab.select_specific_file(str(last))
                tab.table.verticalScrollBar().setValue(15)
            else:
                assert work.data["delivery"] == {"panel": 1, "path": str(other)}
                assert "납품" in win.workspace_ui.header_buttons[1].text()
                assert str(last) in tab.selected_file_paths()
                assert tab.table.verticalScrollBar().value() == 15
                assert work.data["tags"][str(first)] == "검토" and work.data["recent"][0] == str(last)
                assert work.data["baskets"]["기본"] == [str(first), str(last)]
                win.toggle_inspector_pane("preview", True)
                inspector.inspect_path(str(pdf))
                wait()
                assert inspector.rich.page.value() == 3
                assert inspector.rich.pdf.pageNavigator().currentPage() == 2
                win.close_inspector_pane()
                first.write_bytes(b"new contents")
                versions = Collections(work, 1)
                versions.show()
                wait()
                assert versions.tree.topLevelItem(0).text(2) == "승인본 재확인"
                versions.reject()
                results = work.start_search("공통")
                wait()
                assert len(results.model.paths) == 2
            print("verified", phase, flush=True)
        except BaseException:
            traceback.print_exc()
        finally:
            win.close()
            qt.quit()

    event_loop = QApplication.exec
    def start(qt):
        QTimer.singleShot(300, inspect)
        return event_loop()
    QApplication.exec = start
    app.run_pyqt6_app()


if __name__ == "__main__":
    probe(sys.argv[1], Path(sys.argv[2]))
