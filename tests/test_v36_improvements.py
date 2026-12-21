"""Automated regression tests for PyQuadDir v3.6.0 improvements."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QTableWidget

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyquaddir_document_edit import EditableDocument
from pyquaddir_html_edit import HtmlEditableModel
from pyquaddir_review import SECTIONS
from pyquaddir_work import Store


def _app():
    return QApplication.instance() or QApplication([])


def _make_pptx_with_table(path: Path) -> None:
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '</Relationships>'
    )
    pres = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>'
    )
    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>'
        '</Relationships>'
    )
    slide1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree>'
        '<p:sp><p:txBody><a:p><a:r><a:rPr lang="ko-KR" b="1"/><a:t>History</a:t></a:r></a:p></p:txBody></p:sp>'
        '<p:graphicFrame><a:graphic><a:graphicData><a:tbl>'
        '<a:tr><a:tc><a:txBody><a:p><a:r><a:rPr b="1"/><a:t>버전</a:t></a:r></a:p></a:txBody></a:tc>'
        '<a:tc><a:txBody><a:p><a:r><a:t>변경내역</a:t></a:r></a:p></a:txBody></a:tc></a:tr>'
        '<a:tr><a:tc><a:txBody><a:p><a:r><a:t>1.0</a:t></a:r></a:p></a:txBody></a:tc>'
        '<a:tc><a:txBody><a:p><a:r><a:t>초안 작성</a:t></a:r></a:p></a:txBody></a:tc></a:tr>'
        '</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
        '</p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("_rels/.rels", rels)
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        zf.writestr("ppt/slides/slide1.xml", slide1)


def test_html_editable_model_preserves_css_scripts_and_attributes():
    html = (
        "<!DOCTYPE html>\r\n"
        "<html>\r\n"
        "<head><style>.hero { color: #ff0000; }</style></head>\r\n"
        "<body>\r\n"
        '  <h1 class="title" data-x="1">보고서 제목</h1>\r\n'
        "  <p>기존 본문 설명</p>\r\n"
        "  <table><tr><th>항목</th><th>값</th></tr><tr><td>건수</td><td>12</td></tr></table>\r\n"
        "  <script>const x = 'keep & intact';</script>\r\n"
        "</body>\r\n"
        "</html>\r\n"
    )
    norm = html.replace("\r\n", "\n")
    model = HtmlEditableModel(norm)
    assert len(model.non_table_blocks) == 2
    assert len(model.tables) == 1
    assert model.tables[0].rows[1][1].text == "12"

    h1 = model.non_table_blocks[0]
    cell = model.tables[0].rows[1][1].blocks[0]
    updated = HtmlEditableModel.apply_edits(norm, {
        (h1.start, h1.end): "수정된 제목",
        (cell.start, cell.end): "25",
    })
    assert '<h1 class="title" data-x="1">수정된 제목</h1>' in updated
    assert "<td>25</td>" in updated
    assert "<style>.hero { color: #ff0000; }</style>" in updated
    assert "<script>const x = 'keep & intact';</script>" in updated


def test_pptx_segment_table_coordinates_and_edit_pane_grid(tmp_path):
    app = _app()
    assert app is not None
    pptx_path = tmp_path / "sample.pptx"
    _make_pptx_with_table(pptx_path)

    doc = EditableDocument(pptx_path)
    assert len(doc.segments) == 5
    assert doc.segments[0].slide == 1 and doc.segments[0].table_idx == 0
    assert doc.segments[4].slide == 1 and doc.segments[4].table_idx == 1
    assert (doc.segments[4].row_idx, doc.segments[4].col_idx) == (1, 1)

    from PyQt6.QtWidgets import QWidget
    from pyquaddir_document_edit import DocumentEditPane
    host = QWidget()
    pane = DocumentEditPane(host, lambda: None)
    pane.set_target(str(pptx_path), True)
    pane.begin_edit()
    assert pane.mode_tabs.currentIndex() == 0
    tables = pane.structured_host.findChildren(QTableWidget)
    assert len(tables) == 1
    tbl = tables[0]
    assert tbl.rowCount() == 2 and tbl.columnCount() == 2
    assert tbl.item(1, 1).text() == "초안 작성"
    tbl.item(1, 1).setText("검수 완료")
    assert pane.save_document() is True

    reloaded = EditableDocument(pptx_path)
    assert reloaded.segments[4].text == "검수 완료"
    with zipfile.ZipFile(pptx_path) as zf:
        xml_text = zf.read("ppt/slides/slide1.xml").decode("utf-8")
    assert 'a:rPr lang="ko-KR" b="1"' in xml_text
    assert 'a:rPr b="1"' in xml_text
    assert "검수 완료" in xml_text


def test_stash_rebrand_preserves_internal_store_key(tmp_path):
    assert SECTIONS[0] == "임시 보관함"
    store = Store(tmp_path)
    target = tmp_path / "memo.txt"
    target.write_text("hello", encoding="utf-8")
    assert store.add([str(target)]) == 1
    assert Store(tmp_path).data["baskets"]["기본"] == [str(target)]


def test_viewer_find_panel_lists_jumps_and_replaces_checked_only(tmp_path):
    app = _app()
    assert app is not None
    from pyquaddir_document_edit import DocumentEditPane
    from pyquaddir_viewer_find import ViewerFindPanel

    txt_path = tmp_path / "notes.txt"
    txt_path.write_text("하나 target 둘\n셋 target 넷\n다섯 target 여섯", encoding="utf-8")

    from PyQt6.QtWidgets import QWidget
    host_widget = QWidget()
    host_widget.main_window = type("W", (), {"dark_mode": False})()
    host_widget.doc_editor = DocumentEditPane(host_widget, lambda: None)
    host_widget.doc_editor.set_target(str(txt_path), True)
    host_widget.doc_editor.begin_edit()
    host_widget.rich = None
    host_widget.text_preview = None
    host_widget.preview_draft = lambda: None

    panel = ViewerFindPanel(host_widget)
    panel.open_panel(replace=True, initial="target")
    assert len(panel.matches) == 3
    assert panel.results.topLevelItemCount() == 3

    # Uncheck middle match; only 1st and 3rd should be replaced
    panel.results.topLevelItem(1).setCheckState(0, Qt.CheckState.Unchecked)
    panel.replace_edit.setText("DONE")
    replaced = panel.apply_checked_replacements()
    assert replaced == 2
    draft = host_widget.doc_editor._changes[0]
    assert draft == "하나 DONE 둘\n셋 target 넷\n다섯 DONE 여섯"


def test_favorites_default_true_dark_mode_and_tab_specs(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()

    script = f"""
import os, sys, traceback
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
import pyquaddir
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
pyquaddir.set_active_profile({str(profile)!r})
pyquaddir.save_app_config({{"dark_mode": False}})
original_exec = QApplication.exec
errors = []
def check():
    app = QApplication.instance()
    try:
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        win._is_initializing = False
        assert app.style().objectName().lower() == "fusion", app.style().objectName()
        # 1. Favorites bar defaults True when key is absent
        assert win.favorites_visible is True
        assert not win.fav_tb.isHidden()
        # 2. Theme button visible & enabled
        assert win.btn_theme.isEnabled() and not win.btn_theme.isHidden()
        # 3. Overflow menu '다크 모드로 전환' actually toggles dark mode!
        assert win.dark_mode is False, f"expected False got {{win.dark_mode}}"
        win.overflow.menu().aboutToShow.emit()
        dm_act = next(a for a in win.overflow.menu().actions() if a.text() == "다크 모드로 전환")
        dm_act.trigger()
        app.processEvents()
        assert win.dark_mode is True, "Overflow dark mode action did not toggle"
        assert app.palette().window().color().lightness() < 60
        # 4. Tab height spec & Stash toolbar button
        assert "min-height: 28px" in win.styleSheet()
        assert hasattr(win, "btn_stash") and win.btn_stash.text().startswith("임시 보관함")
        # 5. Minimized save preserves explicit favorites_visible flag
        win.fav_tb.hide()
        win.save_config()
        assert win._exit_snapshot["favorites_visible"] is True
        assert win._exit_snapshot["dark_mode"] is True
        print("V36_WIN_OK", flush=True)
        win.close()
    except BaseException:
        errors.append(traceback.format_exc())
    finally:
        app.quit()
def exec_probe(self):
    QTimer.singleShot(300, check)
    return original_exec()
QApplication.exec = exec_probe
try:
    pyquaddir.run_pyqt6_app()
except SystemExit as exc:
    assert exc.code == 0
if errors:
    print("ERRORS:", errors, flush=True)
    sys.exit(1)
"""
    import subprocess
    proc = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "V36_WIN_OK" in proc.stdout, proc.stdout + "\n" + proc.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shell icons")
def test_shell_icon_high_res_returns_large_image():
    app = _app()
    assert app is not None
    import pyquaddir_jobs as jobs
    img = jobs._shell_image(".pptx", target_px=64)
    assert img is not None and not img.isNull()
    assert img.width() >= 64 and img.height() >= 64


def test_pptx_multiparagraph_table_cell_detail_editor_preserves_all_paragraphs(tmp_path):
    app = _app()
    assert app is not None
    pptx_path = tmp_path / "multi_para.pptx"
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '</Relationships>'
    )
    pres = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>'
    )
    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>'
        '</Relationships>'
    )
    slide1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:graphicFrame><a:graphic><a:graphicData><a:tbl>'
        '<a:tr><a:tc><a:txBody><a:p><a:r><a:rPr b="1"/><a:t>버전</a:t></a:r></a:p></a:txBody></a:tc>'
        '<a:tc><a:txBody><a:p><a:r><a:rPr b="1"/><a:t>변경내역</a:t></a:r></a:p></a:txBody></a:tc></a:tr>'
        '<a:tr><a:tc><a:txBody><a:p><a:r><a:t>0.01</a:t></a:r></a:p></a:txBody></a:tc>'
        '<a:tc><a:txBody>'
        '<a:p><a:r><a:rPr b="1"/><a:t>최초 작성</a:t></a:r></a:p>'
        '<a:p><a:r><a:t>1. 대시보드 요약 기준</a:t></a:r></a:p>'
        '<a:p><a:r><a:t>2. 매출 집계 기준 반영</a:t></a:r></a:p>'
        '</a:txBody></a:tc></a:tr>'
        '</a:tbl></a:graphicData></a:graphic></p:graphicFrame></p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(pptx_path, "w") as zf:
        zf.writestr("_rels/.rels", rels)
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        zf.writestr("ppt/slides/slide1.xml", slide1)

    from PyQt6.QtWidgets import QWidget
    from pyquaddir_document_edit import DocumentEditPane
    host = QWidget()
    pane = DocumentEditPane(host, lambda: None)
    pane.set_target(str(pptx_path), True)
    pane.begin_edit()

    tables = pane.structured_host.findChildren(QTableWidget)
    assert len(tables) == 1
    tbl = tables[0]
    expected_cell = "최초 작성\n1. 대시보드 요약 기준\n2. 매출 집계 기준 반영"
    assert tbl.item(1, 1).text() == expected_cell
    # Auto-selected widest content cell populates spacious cell_detail_editor
    assert pane.cell_detail_editor.toPlainText() == expected_cell
    assert not pane.cell_detail_panel.isHidden()

    # Edit only line 2 and save — all 3 paragraphs and line 1 bold style stay preserved
    pane.cell_detail_editor.setPlainText("최초 작성\n1. 수정된 대시보드 기준\n2. 매출 집계 기준 반영")
    assert pane.save_document() is True

    with zipfile.ZipFile(pptx_path) as zf:
        xml_text = zf.read("ppt/slides/slide1.xml").decode("utf-8")
    assert '<a:rPr b="1"/><a:t>최초 작성</a:t>' in xml_text
    assert "<a:t>1. 수정된 대시보드 기준</a:t>" in xml_text
    assert "<a:t>2. 매출 집계 기준 반영</a:t>" in xml_text

    # Adding an extra 4th line merges safely into last paragraph without DocumentEditError
    pane.set_target(str(pptx_path), True)
    pane.begin_edit()
    pane.cell_detail_editor.setPlainText("최초 작성\n1. 수정된 대시보드 기준\n2. 매출 집계 기준 반영\n추가 메모")
    assert "초과한 1줄" in pane.cell_detail_hint.text()
    assert pane.save_document() is True
    with zipfile.ZipFile(pptx_path) as zf:
        xml_text2 = zf.read("ppt/slides/slide1.xml").decode("utf-8")
    assert "<a:t>2. 매출 집계 기준 반영 추가 메모</a:t>" in xml_text2


def test_hwpx_full_document_table_and_cell_detail_editor(tmp_path):
    app = _app()
    assert app is not None
    hwpx_path = tmp_path / "report.hwpx"
    ns = "http://www.hancom.co.kr/hwpml/2011/paragraph"
    section_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<hp:body xmlns:hp="{ns}">'
        '<hp:p><hp:r><hp:t>문서 제목</hp:t></hp:r></hp:p>'
        '<hp:tbl>'
        '<hp:tr><hp:tc><hp:p><hp:r><hp:t>구분</hp:t></hp:r></hp:p></hp:tc>'
        '<hp:tc><hp:p><hp:r><hp:t>내용</hp:t></hp:r></hp:p></hp:tc></hp:tr>'
        '<hp:tr><hp:tc><hp:p><hp:r><hp:t>항목</hp:t></hp:r></hp:p></hp:tc>'
        '<hp:tc><hp:p><hp:r><hp:t>첫 줄</hp:t></hp:r></hp:p>'
        '<hp:p><hp:r><hp:t>둘째 줄</hp:t></hp:r></hp:p></hp:tc></hp:tr>'
        '</hp:tbl></hp:body>'
    )
    with zipfile.ZipFile(hwpx_path, "w") as zf:
        zf.writestr("mimetype", "application/hwp+zip")
        zf.writestr("Contents/section0.xml", section_xml.encode("utf-8"))
        zf.writestr("Preview/PrvText.txt", "문서 제목\r\n<구분><내용>\r\n<항목><첫 줄 둘째 줄>".encode("utf-8"))

    from PyQt6.QtWidgets import QWidget
    from pyquaddir_document_edit import DocumentEditPane
    host = QWidget()
    pane = DocumentEditPane(host, lambda: None)
    pane.set_target(str(hwpx_path), True)
    pane.begin_edit()

    assert pane.mode_tabs.currentIndex() == 0
    assert pane.mode_tabs.tabText(0) == "문서 전체 편집"
    tables = pane.structured_host.findChildren(QTableWidget)
    assert len(tables) == 1
    assert tables[0].item(1, 1).text() == "첫 줄\n둘째 줄"
    assert pane.cell_detail_editor.toPlainText() == "첫 줄\n둘째 줄"

    pane.cell_detail_editor.setPlainText("첫 줄\n한글 셀 수정 완료")
    assert pane.save_document() is True

    with zipfile.ZipFile(hwpx_path) as zf:
        xml_out = zf.read("Contents/section0.xml").decode("utf-8")
        prv_out = zf.read("Preview/PrvText.txt").decode("utf-8")
    assert "<hp:t>첫 줄</hp:t>" in xml_out
    assert "<hp:t>한글 셀 수정 완료</hp:t>" in xml_out
    assert "한글 셀 수정 완료" in prv_out


def test_all_overflow_view_layout_and_header_menus_enabled(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()

    script = f"""
import os, sys, traceback
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
import pyquaddir
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
pyquaddir.set_active_profile({str(profile)!r})
pyquaddir.save_app_config({{"dark_mode": False}})
original_exec = QApplication.exec
errors = []
def check():
    app = QApplication.instance()
    try:
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        win._is_initializing = False
        # 1. Every action & submenu in '더 보기 ▼' must be enabled!
        ov = win.overflow.menu()
        ov.aboutToShow.emit()
        ov_actions = [a for a in ov.actions() if not a.isSeparator()]
        assert len(ov_actions) >= 15, [a.text() for a in ov_actions]
        disabled_ov = [a.text() for a in ov_actions if not a.isEnabled()]
        assert not disabled_ov, f"Disabled overflow items: {{disabled_ov}}"
        for a in ov_actions:
            sub = a.menu()
            if sub is not None:
                assert sub.isEnabled(), f"Disabled submenu object: {{a.text()}}"
        # 2. Trigger a real submenu item inside '정렬' to prove live execution
        sort_act = next(a for a in ov_actions if a.text() == "정렬")
        sort_menu = sort_act.menu()
        sort_menu.aboutToShow.emit()
        mod_act = next(sa for sa in sort_menu.actions() if "수정한 날짜" in sa.text())
        assert mod_act.isEnabled()
        mod_act.trigger()
        app.processEvents()
        assert win.active_pane().current_tab().sort_by == "modified"
        # 3. Check view_menu, layout_menu, new_menu, and pane header menu
        win.view_menu.aboutToShow.emit()
        assert all(a.isEnabled() for a in win.view_menu.actions() if not a.isSeparator())
        win.layout_menu.aboutToShow.emit()
        assert all(a.isEnabled() for a in win.layout_menu.actions() if not a.isSeparator())
        new_menu = win.btn_new.menu()
        new_menu.aboutToShow.emit()
        assert all(a.isEnabled() for a in new_menu.actions() if not a.isSeparator())
        hdr_menu = win.workspace_ui.header_buttons[0].menu()
        hdr_menu.aboutToShow.emit()
        assert all(a.isEnabled() for a in hdr_menu.actions() if not a.isSeparator() and "복원" not in a.text())
        # 4. Also verify narrow mode (when 보기/레이아웃 move into 더 보기 ▼)
        win.btn_view.setVisible(False)
        win.btn_layout_menu.setVisible(False)
        ov.aboutToShow.emit()
        assert win.view_menu.isEnabled() and win.layout_menu.isEnabled()
        print("MENU_AUDIT_OK", flush=True)
        win.close()
    except BaseException:
        errors.append(traceback.format_exc())
    finally:
        app.quit()
def exec_probe(self):
    QTimer.singleShot(300, check)
    return original_exec()
QApplication.exec = exec_probe
try:
    pyquaddir.run_pyqt6_app()
except SystemExit as exc:
    assert exc.code == 0
if errors:
    print("ERRORS:", errors, flush=True)
    sys.exit(1)
"""
    import subprocess
    proc = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0 and "MENU_AUDIT_OK" in proc.stdout, proc.stdout + "\n" + proc.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shell icons")
def test_shell_icon_lockfree_cache_and_contention_recovery():
    app = _app()
    assert app is not None
    import threading, time
    import pyquaddir_jobs as jobs
    from PyQt6.QtGui import QImage

    # 1. Warm the lock-free cache for .pptx
    first = jobs.file_type_image(".pptx", target_px=64)
    assert isinstance(first, QImage) and not first.isNull()

    # 2. Hold _icon_lock on another thread: cached .pptx MUST still return immediately
    held = threading.Event()
    release = threading.Event()

    def blocker():
        with jobs._icon_lock:
            held.set()
            release.wait(2.0)

    t = threading.Thread(target=blocker)
    t.start()
    try:
        assert held.wait(1.0)
        cached_hit = jobs.file_type_image(".pptx", target_px=64)
        assert cached_hit is first

        # 3. Uncached ext waits and recovers when wait_timeout > lock hold time
        fake_key = (".zzqtest", 128)
        jobs._resolved_icons.pop(fake_key, None)
        threading.Timer(0.08, release.set).start()
        t0 = time.monotonic()
        res = jobs.file_type_image(".zzqtest", target_px=64, wait_timeout=1.0)
        assert (time.monotonic() - t0) >= 0.05
        assert res is None or isinstance(res, QImage)
    finally:
        release.set()
        t.join(timeout=2.0)
