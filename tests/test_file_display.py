"""Exercise file icons and crowded folder tabs in an isolated real Qt window."""
from pathlib import Path
import os
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]


def probe(root):
    from PyQt6.QtCore import QRect, QTimer, Qt
    from PyQt6.QtGui import QFontDatabase, QImage
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QToolButton
    sys.path.insert(0, str(ROOT))
    import pyquaddir as app
    from pyquaddir_menu_selftest import wait_for_jobs

    data = root / "03.프로젝트 담당자"
    names = ["01.일정 및 범위관리", "02.설계 담당자", data.name, "04.검토 담당자",
             "05.검토 문서(미정)", "06.주간보고 관리", "07.테스트 담당자", "08.운영 매뉴얼"]
    folders = [str(root / n) for n in names]
    for folder in folders:
        Path(folder).mkdir()
    for name in ["화면목록.XLSX", "작성지침.md", "기준정보.json", "업무일정.xlsx", "기타.pqtest"]:
        (data / name).touch()
    pic = QImage(40, 40, QImage.Format.Format_RGB32)
    pic.fill(Qt.GlobalColor.red)
    assert pic.save(str(data / "사진.png"))
    app.set_active_profile(profile_dir=str(root / "profile"))
    app.save_app_config({"dark_mode": False, "layout_mode": "2h", "pane_tabs": [folders] + [[folders[0]]] * 3,
                         "window_geometry": [0, 0, 1800, 800, False]})
    original = QApplication.exec
    errors = []

    def check():
        a = QApplication.instance()
        w = next(x for x in a.topLevelWidgets() if hasattr(x, "panes"))
        try:
            w.resize(1800, 800)
            w.set_layout_mode("2h")
            pane = w.panes[0]
            tabs = pane.tab_widget
            bar = tabs.tabBar()
            tabs.setCurrentIndex(2)
            tab = pane.current_tab()

            def capture(mode):
                tab.set_view_mode(mode)
                wait_for_jobs(w)
                QTest.qWait(80)
                table = tab.stack.currentWidget() is tab.table
                items = ([tab.table.item(i, 0) for i in range(tab.table.rowCount())] if table
                         else [tab.icon_list.item(i) for i in range(tab.icon_list.count())])
                if os.environ.get("PQ_CAPTURE"):
                    tab.address_edit.setText("C:/업무/" + data.name)
                    pane.grab(QRect(0, 0, pane.width(), 330)).save(
                        str(Path(os.environ["PQ_CAPTURE"]) / (mode + ".png")))
                return {Path(path).name: it.icon() for it in items
                        if (path := it.data(Qt.ItemDataRole.UserRole)) and Path(path).parent == data}

            icons = capture("details")
            print("widths", [bar.tabRect(i).width() for i in range(tabs.count())])
            for mode in ("details", "large_icons"):
                if mode != "details":
                    icons = capture(mode)
                assert len(icons) == 6 and all(not icon.isNull() for icon in icons.values())
                images = {n: icon.pixmap(22, 22).toImage() for n, icon in icons.items()}
                assert images["화면목록.XLSX"] == images["업무일정.xlsx"]
                assert images["화면목록.XLSX"] != images["기타.pqtest"]
                assert images["작성지침.md"] != images["화면목록.XLSX"]
                assert images["기준정보.json"] != images["화면목록.XLSX"]
                assert tab._thumbnails_ready == 1
                assert images["사진.png"].pixelColor(10, 10).name() == "#ff0000"

            assert all(n in tabs.tabText(i) for i, n in enumerate(names))
            assert all(bar.tabRect(i).width() >= bar.fontMetrics().horizontalAdvance(n)
                       for i, n in enumerate(names))
            arrows = [b for b in bar.findChildren(QToolButton) if b.isVisible()]
            assert bar.usesScrollButtons() and len(arrows) == 2
            before = bar.tabRect(0).left()
            max(arrows, key=lambda b: b.x()).click()
            QTest.qWait(50)
            assert bar.tabRect(0).left() < before
            for i in (7, 0, 2):
                tabs.setCurrentIndex(i)
                QTest.qWait(40)
                assert bar.rect().contains(bar.tabRect(i).center())
                assert folders[i] in tabs.tabToolTip(i)
            w.workspace_ui._set_density(pane, True)
            capture("tiles")
            for i in (1, 2, 3, 6):
                assert names[i] in tabs.tabText(i), tabs.tabText(i)
            w._toggle_theme()
            capture("list")
            w.show_icons = False
            assert all(icon.isNull() for icon in capture("content").values())
        except BaseException:
            errors.append(traceback.format_exc())
        finally:
            w.close()
            a.quit()

    def run(a):
        for name in ("malgun", "malgunbd", "seguisym", "segoeui", "segoeuib", "arial"):
            font = Path(os.environ.get("WINDIR", ".")) / "Fonts" / (name + ".ttf")
            if font.is_file():
                QFontDatabase.addApplicationFont(str(font))
        QTimer.singleShot(350, check)
        return original()
    QApplication.exec = run
    try:
        app.run_pyqt6_app()
    except SystemExit as exc:
        assert exc.code in (0, None)
    assert not errors, errors


def test_file_types_and_crowded_tabs(tmp_path):
    result = subprocess.run([sys.executable, "-B", __file__, str(tmp_path)], cwd=ROOT,
                            env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), timeout=35,
                            capture_output=True, text=True)
    assert not result.returncode, result.stdout + result.stderr


if __name__ == "__main__":
    probe(Path(sys.argv[1]))
