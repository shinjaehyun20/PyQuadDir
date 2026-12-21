# File: tests/test_viewer_resize_ui.py
"""검증: BuiltinFileViewerDialog 최소화/최대화/비율 전환 & DocumentEditPanel 상세창 확대 토글."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pyquaddir  # noqa: E402


def _qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyle("Fusion")
    return app


def _load_qdir_classes() -> dict:
    src_path = Path(pyquaddir.__file__)
    source = src_path.read_text(encoding="utf-8")
    marker = "    app = QApplication(sys.argv)"
    patched = source.replace(marker, "    return locals()\n" + marker, 1)
    ns = dict(pyquaddir.__dict__)
    ns["__name__"] = "pyquaddir_test_resize"
    exec(compile(patched, str(src_path), "exec"), ns)
    with tempfile.TemporaryDirectory() as td:
        ns["set_active_profile"](profile_dir=td)
        return ns["run_pyqt6_app"]()


def test_viewer_dialog_minmax_ratio_and_cell_expand(tmp_path: Path) -> None:
    app = _qapp()
    sample = tmp_path / "note.txt"
    sample.write_text("hello world\nline 2\n", encoding="utf-8")

    env = _load_qdir_classes()
    QDirMainWindow = env["QDirMainWindow"]
    BuiltinFileViewerDialog = env["BuiltinFileViewerDialog"]

    os.environ["QDIR_PROFILE_DIR"] = str(tmp_path / "prof")
    main_win = QDirMainWindow()
    dlg = BuiltinFileViewerDialog(str(sample), main_win.panes[0])
    dlg.show()
    app.processEvents()

    flags = dlg.windowFlags()
    assert bool(flags & Qt.WindowType.WindowMaximizeButtonHint)
    assert bool(flags & Qt.WindowType.WindowMinimizeButtonHint)
    assert dlg.viewer.split_view.handleWidth() == 8

    # Ensure a left widget exists so ratio switching exercises hide/show
    left_dummy = QWidget()
    dlg.viewer.split_view.insertWidget(0, left_dummy)
    dlg.viewer.split_view.show()
    app.processEvents()

    dlg.apply_split_ratio("wide_edit")
    app.processEvents()
    assert dlg._split_ratio_mode == "wide_edit"
    assert left_dummy.isHidden() is False

    dlg.apply_split_ratio("full_edit")
    app.processEvents()
    assert dlg._split_ratio_mode == "full_edit"
    assert left_dummy.isHidden() is True

    dlg.apply_split_ratio("even")
    app.processEvents()
    assert dlg._split_ratio_mode == "even"
    assert left_dummy.isHidden() is False

    # Verify cell detail expand toggle on real doc_editor
    editor = dlg.viewer.doc_editor
    editor.show()
    editor.mode_tabs.setCurrentIndex(0)
    editor.cell_detail_panel.show()
    app.processEvents()

    assert editor.structured_splitter.handleWidth() == 8
    assert editor.structured_scroll.isHidden() is False
    editor.cell_detail_expand_btn.setChecked(True)
    app.processEvents()
    assert editor.structured_scroll.isHidden() is True
    assert editor.cell_detail_expand_btn.text() == "목록 함께 보기"

    editor.cell_detail_expand_btn.setChecked(False)
    app.processEvents()
    assert editor.structured_scroll.isHidden() is False
    assert editor.cell_detail_expand_btn.text() == "상세창 확대"

    dlg.reject()
    main_win.close()
    app.processEvents()
