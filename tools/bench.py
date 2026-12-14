"""Run on an empty temporary profile. Output names identify the build and scale."""
import os
import sys
import json
import time
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
label = sys.argv[1]
scale = os.environ.get("QT_SCALE_FACTOR", "1")
out = root / "docs" / "bench" / f"{label}-{scale}"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtGui import QImage, QColor
from PyQt6.QtCore import QRect, QTimer
from PyQt6.QtWidgets import QApplication

data = Path(tempfile.gettempdir()) / "pq-v34-data"
small, large, images = (data / s for s in ("sample", "large", "images"))
for folder, n in [(small, 35), (large, 20000), (images, 200)]:
    folder.mkdir(parents=True, exist_ok=True)
    if len(list(folder.iterdir())) != n:
        for i in range(n):
            if folder == images:
                img = QImage(1024, 768, QImage.Format.Format_RGB32)
                img.fill(QColor.fromHsv(i % 360, 140, 210))
                assert img.save(str(folder / f"image-{i:03}.png"))
            else:
                (folder / f"sample-{i:05}.txt").touch()

clock = time.perf_counter
started = clock()
import pyquaddir as q
profile = Path(tempfile.mkdtemp())
q.set_active_profile(profile_dir=str(profile))
q.save_app_config({"pane_tabs": [[str(small)]] * 4, "layout_mode": "quad",
                   "window_geometry": [0, 0, 1440, 900, False], "favorites": []})


class Screen:
    def availableGeometry(self):
        return QRect(0, 0, 1920, 1080)


QApplication.screens = staticmethod(lambda: [Screen()])
original = QApplication.exec
result = {"scale": scale, "version": q.APP_VERSION}
errors = []


def measure():
    app = QApplication.instance()
    win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
    tab = win.active_pane().current_tab()
    table = tab.table

    def pump(until, limit=90):
        start = clock()
        while not until():
            app.processEvents()
            if clock() - start > limit:
                raise TimeoutError(result)
            time.sleep(.001)
        app.processEvents()

    def elapsed(t):
        return round(1000 * (clock() - t), 2)

    try:
        pump(lambda: table.rowCount() >= 35)
        table.viewport().repaint()
        result["startup_ms"] = elapsed(started)
        pump(lambda: elapsed(started) > 650)
        win.resize(1440, 900)
        for mode in ("quad", "2h"):
            if mode != "quad":
                win.set_layout_mode(mode)
            wait = clock()
            pump(lambda: elapsed(wait) > 150)
            app.processEvents()
            if mode == "quad" or scale == "1":
                for pane in win.panes:
                    pane.path_title_label.setText("C:/sample")
                    pane.current_tab().address_edit.setText("C:/sample")
                win.statusBar().showMessage("샘플 폴더 · 파일 35개")
                assert win.grab().save(str(out) + "-" + mode + ".png")
            if mode == "quad":
                result["height"] = table.viewport().height()
        if scale == "1":
            t = clock()
            tab.navigate_to(str(large))
            pump(lambda: table.rowCount() > 1 and "sample-" in table.item(1, 0).text()
                 and large.name in table.item(1, 0).data(256))
            table.viewport().repaint()
            result["first_ms"] = elapsed(t)
            from PyQt6.QtTest import QTest
            from PyQt6.QtCore import Qt
            key_time = clock()
            QTest.keyClick(win, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
            app.processEvents()
            if tab.address_edit.hasSelectedText():
                result["key_ms"] = elapsed(key_time)
            table.setFocus()
            pump(lambda: table.rowCount() >= 20001)
            result["full_ms"] = elapsed(t)
            frames = []
            for i in range(100):
                tick = clock()
                table.verticalScrollBar().setValue(i * 120)
                app.processEvents()
                table.viewport().repaint()
                frames.append(elapsed(tick))
            result["scroll_ms"] = frames
            result["scroll_under_16_67"] = sum(g < 1000/60 for g in frames)
            if hasattr(win, "jobs"):
                groups = []
                for mode in ("type", "none") * 2:
                    tick = clock()
                    tab.set_group_by(mode)
                    call = elapsed(tick)
                    gaps = []
                    while tab._loading:
                        tick = clock()
                        app.processEvents()
                        gaps.append(elapsed(tick))
                        time.sleep(.001)
                    assert table.rowCount() >= 20001
                    groups.append([call, max(gaps)])
                result["group_ms"] = groups
            tab.navigate_to(str(small))
            pump(lambda: table.rowCount() == 36)
            t = clock()
            gaps = []
            tab.navigate_to(str(images))
            while True:
                app.processEvents()
                gaps.append(elapsed(t))
                t = clock()
                if table.rowCount() == 201 and not getattr(tab, "_loading", False):
                    break
                if sum(gaps) > 90000:
                    raise TimeoutError("images")
                time.sleep(.001)
            table.viewport().repaint()
            gaps.append(elapsed(t))
            result["image_max_ms"] = max(gaps)
            result["image_ticks"] = len(gaps)
            if hasattr(tab, "_thumbnails_ready"):
                result["icons_applied"] = tab._thumbnails_ready
                assert tab._thumbnails_ready == 200
            result["search_available"] = hasattr(win, "open_search")
            if os.getenv("PQ_NETWORK"):
                t = clock()
                assert tab.navigate_to(os.environ["PQ_NETWORK"])
                assert Path(tab.current_path) == Path(os.environ["PQ_NETWORK"])
                pump(lambda: not getattr(tab, "_loading", False))
                result["network_ms"] = elapsed(t)
                result["network_rows"] = table.rowCount()
        if scale == "1":
            win.resize(320, 420)
            app.processEvents()
            result["minimum_window"] = [win.width(), win.height()]
            if hasattr(win, "overflow"):
                assert win.overflow.isVisible()
        out.with_suffix(out.suffix + ".json").write_text(json.dumps(result, indent=2))
        print(result, flush=True)
    except BaseException as e:
        import traceback
        traceback.print_exc()
        errors.append(e)
    finally:
        win.close()
        app.quit()


def hook(app):
    from PyQt6.QtGui import QFontDatabase
    for name in ("malgun", "malgunbd"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{name}.ttf")
    for font in ("seguisym", "segoeui", "arial", "consola"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{font}.ttf")
    QTimer.singleShot(0, measure)
    return original()


QApplication.exec = hook
try:
    q.run_pyqt6_app()
except SystemExit as e:
    if errors:
        raise errors[0]
    raise
