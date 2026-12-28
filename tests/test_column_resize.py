"""Tests for interactive `이름` column resizing, auto-fill, persistence, and sync."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _run_probe(code: str) -> None:
    with tempfile.TemporaryDirectory(prefix="pyquaddir_colresize_") as tmp:
        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["USERPROFILE"] = tmp
        env["HOME"] = tmp
        if sys.platform == "win32":
            env.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))
        proc = subprocess.run(
            [sys.executable, "-B", "-c", code, str(ROOT), tmp],
            env=env,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise AssertionError(
                f"Offscreen Qt probe failed (rc={proc.returncode}):\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )


class ColumnResizeTests(unittest.TestCase):
    def test_name_column_interactive_autofill_persist_sync_and_reset(self) -> None:
        probe = r'''
import json
import sys
import traceback
from pathlib import Path

root = Path(sys.argv[1])
tmp = Path(sys.argv[2])
sys.path.insert(0, str(root))

from PyQt6.QtCore import QEvent, QPointF, Qt, QTimer
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QHeaderView

import pyquaddir
import pyquaddir_controls

profile = tmp / "profile"
data = tmp / "data"
profile.mkdir()
data.mkdir()
(data / "그로스잇_할리스_BO화면설계서_아주긴파일이름테스트_20261228.xlsx").write_text("x", encoding="utf-8")

config_file = profile / ".qdir_session.json"
config_file.write_text(json.dumps({
    "pane_tabs": [[str(data)]] * 4,
    "layout_mode": "quad",
    "window_geometry": [10, 10, 1400, 900, False],
}), encoding="utf-8")

original_exec = QApplication.exec
errors = []

def run():
    app = QApplication.instance()
    try:
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        win.resize(1400, 900)
        QTest.qWait(80)

        tab0 = win.panes[0].tab_widget.currentWidget()
        table0 = tab0.table
        header0 = table0.horizontalHeader()

        # 1. Column 0 must be Interactive and stretchLastSection must be False.
        assert header0.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive, header0.sectionResizeMode(0)
        assert header0.stretchLastSection() is False

        # Add a second tab in pane 0 to test cross-tab sync, plus pane 1 for cross-pane sync.
        tab0_b = win.panes[0].add_new_tab(str(data))
        win.panes[0].tab_widget.setCurrentWidget(tab0)
        table0_b = tab0_b.table
        tab1 = win.panes[1].tab_widget.currentWidget()
        table1 = tab1.table
        app.processEvents()

        # 2. Auto-fill adjusts column 0 width to remaining viewport space (min 180px).
        win.config.pop("name_column_width", None)
        table0.setFixedWidth(700)
        table0._column_density = None
        table0.apply_responsive_columns("desktop")
        app.processEvents()
        vp_w = table0.viewport().width()
        others = sum(table0.columnWidth(i) for i in (1, 2, 3) if not table0.isColumnHidden(i))
        expected = max(180, vp_w - others - 2)
        assert abs(table0.columnWidth(0) - expected) <= 2, (table0.columnWidth(0), expected, vp_w, others)

        # 3. Resizing columns 1..3 without dragging column 0 keeps legacy 3-item `columns`
        #    and does NOT pin `name_column_width`.
        table0._column_density = "desktop"
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(10, 10),
            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )
        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease, QPointF(10, 10), QPointF(10, 10),
            Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        )
        header0.column_release.eventFilter(header0.viewport(), press)
        table0.setColumnWidth(1, 70)
        header0.column_release.eventFilter(header0.viewport(), release)
        QTest.qWait(350)
        app.processEvents()

        cols_cfg = win.config.get("columns")
        assert isinstance(cols_cfg, list) and len(cols_cfg) == 3, cols_cfg
        assert cols_cfg[0][1] == 70, cols_cfg
        assert "name_column_width" not in win.config, win.config.get("name_column_width")

        # 4. Dragging column 0 in a 500px-wide medium_pane persists `name_column_width`,
        #    syncs across open tabs/panes, and survives save_config() -> JSON on disk.
        table0.setFixedWidth(500)
        table0._column_density = None
        table0.apply_responsive_columns("desktop")
        app.processEvents()
        assert table0._column_density == "medium_pane", table0._column_density

        header0.column_release.eventFilter(header0.viewport(), press)
        table0.setColumnWidth(0, 420)
        header0.column_release.eventFilter(header0.viewport(), release)
        QTest.qWait(350)
        app.processEvents()

        assert win.config.get("name_column_width") == 420, win.config.get("name_column_width")
        assert table0_b.columnWidth(0) == 420, table0_b.columnWidth(0)
        assert table1.columnWidth(0) == 420, table1.columnWidth(0)

        saved = json.loads(config_file.read_text(encoding="utf-8"))
        assert saved.get("name_column_width") == 420, saved.get("name_column_width")
        assert isinstance(saved.get("columns"), list) and len(saved["columns"]) == 3, saved.get("columns")

        # 5. reset_column_widths clears both keys (persisting null / []) and restores auto-fill.
        pyquaddir_controls.reset_column_widths(table0)
        app.processEvents()
        assert win.config.get("name_column_width") is None, win.config
        assert win.config.get("columns") == [], win.config
        saved_after_reset = json.loads(config_file.read_text(encoding="utf-8"))
        assert saved_after_reset.get("name_column_width") is None, saved_after_reset
        assert saved_after_reset.get("columns") == [], saved_after_reset

        # Restore free width before closing
        table0.setMinimumWidth(0)
        table0.setMaximumWidth(16777215)
        win.close()
        print("ALL_COLUMN_RESIZE_CHECKS_OK")
    except BaseException:
        errors.append(traceback.format_exc())
    finally:
        app.quit()

def exec_with_probe(app):
    QTimer.singleShot(350, run)
    return original_exec()

QApplication.exec = exec_with_probe
try:
    pyquaddir.main(["--engine", "qt", "--profile-dir", str(profile)])
except SystemExit as exc:
    assert exc.code in (0, None), exc.code
assert not errors, errors
'''
        _run_probe(probe)


if __name__ == "__main__":
    unittest.main()
