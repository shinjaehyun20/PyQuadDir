# File: tests/test_markdown_viewer_ui.py
"""T2.0b 순수 PyQt6 인라인 편집 마크다운 + Mermaid 뷰어 UI 통합 테스트."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication, QPushButton

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pyquaddir_markdown_viewer import (
    BlockKind,
    HeadingBlockCard,
    ListBlockCard,
    MarkdownLiveEditorWidget,
    MermaidBlockCard,
    TableBlockCard,
    TextBlockCard,
)

SAMPLE_CRLF_LINES: tuple[str, ...] = (
    "---",
    "title: WorkDesk 라이브 뷰어 검수",
    "track: 1",
    "---",
    "",
    "# 1. 아키텍처 개요",
    "",
    "미리보기에서 **클릭 즉시 수정**하고 미수정 블록을 보존합니다.",
    "",
    "| 모듈 | 상태 | 비고 |",
    "| :--- | :---: | ---: |",
    "| 파서 | 완료 | 무손실 |",
    "| 뷰어 | 대기 | 순수 PyQt6 |",
    "",
    "```mermaid",
    "sequenceDiagram",
    "    participant U as 사용자",
    "    participant E as 라이브에디터",
    "    U->>E: 다이어그램 클릭",
    "    E-->>U: 코드 드로어 오픈",
    "```",
    "",
    "```mermaid",
    "flowchart LR",
    "    A[블록 클릭] --> B{편집 완료}",
    "    B -->|Ctrl+S| C[원자적 저장]",
    "```",
    "",
    "```python",
    "def ping() -> str:",
    "    return 'ok'",
    "```",
    "",
    "- [ ] 표 셀 편집 테스트",
    "- [x] 오프라인 벡터 렌더",
    "",
    "> 외부 네트워크 호출 0건을 보장합니다.",
    "",
)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _write_sample_file(tmp_path: Path, newline: str = "\r\n") -> Path:
    md_path = tmp_path / "live_spec.md"
    raw = newline.join(SAMPLE_CRLF_LINES)
    md_path.write_bytes(raw.encode("utf-8"))
    return md_path


def test_modes_toolbar_and_theme_switch(qapp: QApplication, tmp_path: Path) -> None:
    md_file = _write_sample_file(tmp_path)
    widget = MarkdownLiveEditorWidget(dark=True)
    widget.resize(1280, 820)
    widget.show()
    widget.load_file(md_file)
    qapp.processEvents()

    assert widget.doc is not None
    assert not widget.doc.is_dirty
    assert widget.dirty_badge.text() == "저장됨"
    assert widget.findChild(QPushButton, "MdModeLiveBtn") is not None
    assert widget.findChild(QPushButton, "MdModeSplitBtn") is not None
    assert widget.findChild(QPushButton, "MdModeRawBtn") is not None
    assert widget.findChild(QPushButton, "MdSaveBtn") is not None

    widget.set_mode("split")
    qapp.processEvents()
    assert widget.mode == "split"
    assert widget.live_scroll.isVisible()
    assert widget.raw_editor.isVisible()

    widget.set_mode("raw")
    qapp.processEvents()
    assert widget.mode == "raw"
    assert not widget.live_scroll.isVisible()
    assert widget.raw_editor.isVisible()

    widget.set_mode("live")
    widget.apply_theme(dark=False)
    widget.apply_theme(dark=True)
    qapp.processEvents()
    assert not widget.doc.is_dirty
    widget.close()


def test_checkbox_table_heading_paragraph_and_mermaid_inline_edits(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    md_file = _write_sample_file(tmp_path, newline="\r\n")
    original_bytes = md_file.read_bytes()
    original_sha = hashlib.sha256(original_bytes).hexdigest()

    widget = MarkdownLiveEditorWidget(dark=True)
    widget.resize(1280, 860)
    widget.show()
    widget.load_file(md_file)
    qapp.processEvents()

    assert widget.doc is not None
    fm_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.FRONTMATTER)
    code_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.FENCED_CODE)
    quote_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.BLOCKQUOTE)
    fm_before = fm_block.raw_slice
    code_before = code_block.raw_slice
    quote_before = quote_block.raw_slice

    # 1. 체크박스 1클릭 토글
    lst_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.LIST_BLOCK)
    lst_card = widget._block_cards[lst_block.block_id]
    assert isinstance(lst_card, ListBlockCard)
    lst_card.checkboxes[0].click()
    qapp.processEvents()
    assert widget.doc.is_dirty
    assert widget.dirty_badge.text() == "● 수정됨"
    assert "- [x] 표 셀 편집 테스트" in lst_block.raw_slice

    # 2. GFM 표 셀 및 헤더 편집
    tbl_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.GFM_TABLE)
    tbl_card = widget._block_cards[tbl_block.block_id]
    assert isinstance(tbl_card, TableBlockCard)
    cell_item = tbl_card.table.item(1, 1)
    assert cell_item is not None
    cell_item.setText("진행 중")
    tbl_card.edit_header_cell(2, "검수 메모")
    qapp.processEvents()
    assert "| 뷰어 | 진행 중 | 순수 PyQt6 |" in tbl_block.raw_slice
    assert "| 모듈 | 상태 | 검수 메모 |" in tbl_block.raw_slice
    assert "| :--- | :---: | ---: |" in tbl_block.raw_slice

    # 3. Mermaid 카드 벡터 캔버스 렌더링 및 인라인 코드 드로어 편집
    mm_blocks = [b for b in widget.doc.blocks if b.kind == BlockKind.FENCED_MERMAID]
    assert len(mm_blocks) == 2
    seq_card = widget._block_cards[mm_blocks[0].block_id]
    flow_card = widget._block_cards[mm_blocks[1].block_id]
    assert isinstance(seq_card, MermaidBlockCard)
    assert isinstance(flow_card, MermaidBlockCard)

    pix_seq = seq_card.canvas.grab()
    pix_flow = flow_card.canvas.grab()
    assert not pix_seq.isNull() and pix_seq.height() >= 120
    assert not pix_flow.isNull() and pix_flow.height() >= 110

    seq_card.open_drawer()
    assert seq_card.drawer.isVisible()
    seq_card.code_editor.setPlainText(
        "sequenceDiagram\n    participant U as 사용자\n    participant E as 에디터\n    U->>E: 저장 요청"
    )
    seq_card.apply_changes()
    seq_card.close_drawer()
    qapp.processEvents()
    assert not seq_card.drawer.isVisible()
    assert "U->>E: 저장 요청\r\n" in mm_blocks[0].raw_slice

    # 4. 헤딩 및 문단 인라인 편집
    hd_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.ATX_HEADING)
    hd_card = widget._block_cards[hd_block.block_id]
    assert isinstance(hd_card, HeadingBlockCard)
    hd_card.start_editing()
    hd_card.edit_input.setText("# 1. 라이브 아키텍처 개요")
    hd_card.commit_editing()

    para_block = next(
        b for b in widget.doc.blocks if b.kind == BlockKind.PARAGRAPH and not b.meta.get("leading_blank_only")
    )
    para_card = widget._block_cards[para_block.block_id]
    assert isinstance(para_card, TextBlockCard)
    para_card.start_editing()
    para_card.editor.setPlainText("미리보기 화면에서 곧바로 문단을 다듬었습니다.")
    para_card.commit_editing()

    # 미수정 블록 무손실 확인
    assert not fm_block.dirty and fm_block.raw_slice == fm_before
    assert not code_block.dirty and code_block.raw_slice == code_before
    assert not quote_block.dirty and quote_block.raw_slice == quote_before

    # 5. 원자적 저장 (.bak 백업 생성 및 저장 후 재진입 가짜 더티 0건 확인)
    saved_paths: list[str] = []
    widget.saved.connect(saved_paths.append)
    bak_dir = tmp_path / "md_bak"
    assert widget.save(backup_dir=bak_dir) is True
    qapp.processEvents()

    assert len(saved_paths) == 1
    assert not widget.doc.is_dirty
    assert widget.dirty_badge.text() == "저장됨"

    bak_files = list(bak_dir.glob("*.bak"))
    assert len(bak_files) == 1
    assert hashlib.sha256(bak_files[0].read_bytes()).hexdigest() == original_sha

    saved_text = md_file.read_bytes().decode("utf-8")
    assert saved_text.count("\n") == saved_text.count("\r\n")
    widget.close()


def test_find_and_replace_preserves_unmatched_blocks(qapp: QApplication, tmp_path: Path) -> None:
    md_file = _write_sample_file(tmp_path)
    widget = MarkdownLiveEditorWidget(dark=False)
    widget.load_file(md_file)
    qapp.processEvents()

    assert widget.doc is not None
    fm_block = next(b for b in widget.doc.blocks if b.kind == BlockKind.FRONTMATTER)
    fm_before = fm_block.raw_slice

    hits = widget.find_text("PyQt6", forward=True)
    assert hits == 1
    assert widget.find_count_badge.text() == "1 / 1"

    replaced = widget.replace_current("PyQt6", "PyQt6 Native")
    assert replaced == 1
    assert "PyQt6 Native" in widget.current_text()
    assert not fm_block.dirty and fm_block.raw_slice == fm_before

    multi_hits = widget.find_text("사용자", forward=True)
    assert multi_hits >= 1
    replaced_all = widget.replace_all("사용자", "검수자")
    assert replaced_all == multi_hits
    assert widget.find_text("사용자", forward=True) == 0
    widget.close()
def test_document_view_mounts_markdown_widget_and_delegates_find(qapp: QApplication, tmp_path: Path) -> None:
    from PyQt6.QtWidgets import QWidget
    from pyquaddir_jobs import Jobs
    from pyquaddir_viewer import DocumentView

    md_file = _write_sample_file(tmp_path, newline="\r\n")
    original_sha = hashlib.sha256(md_file.read_bytes()).hexdigest()

    host = QWidget()
    host.main_window = host
    host.main_window.dark_mode = True
    host.jobs = Jobs(host)

    view = DocumentView(host, md_file, ("source", md_file.read_bytes().decode("utf-8")))
    qapp.processEvents()

    assert view.md_widget is not None
    assert view.preview_widget() is view.md_widget
    assert view.stack.currentWidget() is view.md_widget
    # Backwards-compatibility with existing DocumentView tests
    assert view.text.toPlainText().strip() != ""
    assert view.source.toPlainText().strip() != ""

    # Find delegation
    hits = view.find("PyQt6", forward=True)
    assert hits == 1

    # Save refreshes DocumentView source & note
    lst_block = next(b for b in view.md_widget.doc.blocks if b.kind == BlockKind.LIST_BLOCK)
    lst_card = view.md_widget._block_cards[lst_block.block_id]
    lst_card.checkboxes[0].click()
    assert view.md_widget.save(backup_dir=tmp_path / "dv_bak") is True
    assert "- [x] 표 셀 편집 테스트" in view.source.toPlainText()
    assert "저장" in view.note.text()

    bak_files = list((tmp_path / "dv_bak").glob("*.bak"))
    assert len(bak_files) == 1
    assert hashlib.sha256(bak_files[0].read_bytes()).hexdigest() == original_sha

    host.jobs.shutdown()
    host.close()
    qapp.processEvents()


def test_markdown_draft_typing_is_debounced_and_does_not_rebuild_per_keystroke(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    from PyQt6.QtWidgets import QPlainTextEdit, QWidget
    from pyquaddir_jobs import Jobs
    from pyquaddir_viewer import DocumentView

    md_file = _write_sample_file(tmp_path, newline="\r\n")
    base_text = md_file.read_bytes().decode("utf-8")

    host = QWidget()
    host.main_window = host
    host.main_window.dark_mode = True
    host.jobs = Jobs(host)

    editor = QPlainTextEdit(host)
    view = DocumentView(host, md_file, ("source", base_text))
    host.show()
    editor.setFocus()
    qapp.processEvents()

    assert view.md_widget is not None
    rebuild_calls = 0
    orig_rebuild = view.md_widget._rebuild_live_canvas

    def _counting_rebuild(*args, **kwargs):
        nonlocal rebuild_calls
        rebuild_calls += 1
        return orig_rebuild(*args, **kwargs)

    view.md_widget._rebuild_live_canvas = _counting_rebuild

    for i in range(15):
        view.display(base_text + f"\n추가 {i}", draft=True)

    assert rebuild_calls == 0
    assert view._md_draft_timer.isActive() is True

    view._md_draft_timer.stop()
    view._flush_md_draft()
    qapp.processEvents()

    assert rebuild_calls == 1
    assert "추가 14" in view.source.toPlainText()
    assert "추가 14" in view.md_widget.current_text()

    view.stop()
    host.jobs.shutdown()
    host.close()
    qapp.processEvents()


def test_raw_mode_typing_skips_hidden_live_canvas_rebuild_until_mode_switch(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    md_file = _write_sample_file(tmp_path, newline="\r\n")
    widget = MarkdownLiveEditorWidget(dark=True)
    widget.resize(1280, 820)
    widget.show()
    widget.load_file(md_file)
    widget.set_mode("raw")
    qapp.processEvents()

    rebuild_calls = 0
    orig_rebuild = widget._rebuild_live_canvas

    def _counting_rebuild(*args, **kwargs):
        nonlocal rebuild_calls
        rebuild_calls += 1
        return orig_rebuild(*args, **kwargs)

    widget._rebuild_live_canvas = _counting_rebuild

    widget.raw_editor.setPlainText(widget.raw_editor.toPlainText() + "\n원문 편집 테스트\n")
    widget._raw_debounce.stop()
    widget._flush_raw_editor_to_doc()
    qapp.processEvents()

    assert rebuild_calls == 0
    assert widget._live_canvas_stale is True
    assert "원문 편집 테스트" in widget.current_text()

    widget.set_mode("split")
    qapp.processEvents()

    assert rebuild_calls == 1
    assert widget._live_canvas_stale is False
    widget.close()
    qapp.processEvents()


def test_list_and_paragraph_cards_do_not_bloat_and_align_markers_on_baseline(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QLabel, QWidget
    from pyquaddir_jobs import Jobs
    from pyquaddir_viewer import DocumentView

    sample_text = (
        "[Track 2 협의안] POS 4단 가격 비교안 추가\n"
        "\n"
        "1. 가격 우선순위(특수매장가 > 직영/가맹가 > 공통가) 및 협의 필요 4건\n"
        "- B03-002(안)(S12) · B03-006(안)(S35): 매장구분 분기\n"
        "\n"
        "2. [+ 특수매장 추가] 다중 특수매장별 가격 행 및 매장 판매가 조정 범위(±N%) 반영\n"
        "3. B03-004(안)(S22): 대표·소속 아이템 다중 특수매장가·조정 범위(±N%) 연계\n"
    )
    md_file = tmp_path / "파일개요.md"
    md_file.write_text(sample_text, encoding="utf-8")

    host = QWidget()
    host.resize(900, 700)
    host.main_window = host
    host.main_window.dark_mode = False
    host.jobs = Jobs(host)

    view = DocumentView(host, md_file, ("source", sample_text))
    from PyQt6.QtWidgets import QVBoxLayout
    layout = QVBoxLayout(host)
    layout.addWidget(view)
    host.show()
    qapp.processEvents()

    assert view.md_widget is not None
    # Redundant DocumentView source toggle should be hidden for Markdown
    assert not view.toggle.isVisible()

    para_cards = [c for c in view.md_widget._block_cards.values() if isinstance(c, TextBlockCard)]
    assert len(para_cards) == 1
    assert para_cards[0].height() < 52, f"paragraph card bloated to {para_cards[0].height()}px"

    list_cards = [c for c in view.md_widget._block_cards.values() if isinstance(c, ListBlockCard)]
    assert len(list_cards) >= 1
    for lcard in list_cards:
        for i in range(lcard.items_layout.count()):
            row_w = lcard.items_layout.itemAt(i).widget()
            assert row_w is not None
            labels = row_w.findChildren(QLabel)
            assert len(labels) == 2
            marker, text = labels[0], labels[1]
            assert abs(marker.y() - text.y()) <= 2, f"marker y={marker.y()} != text y={text.y()}"
            assert marker.alignment() & Qt.AlignmentFlag.AlignTop
            assert text.alignment() & Qt.AlignmentFlag.AlignTop

    # External edit mode hides duplicate left mode/save controls and shows preview badge
    view.md_widget.set_external_edit_mode(True)
    qapp.processEvents()
    assert not view.md_widget.btn_save.isVisible()
    assert not view.md_widget.btn_mode_live.isVisible()
    assert not view.md_widget.btn_mode_split.isVisible()
    assert not view.md_widget.btn_mode_raw.isVisible()
    assert view.md_widget.external_preview_badge.isVisible()

    view.md_widget.set_external_edit_mode(False)
    qapp.processEvents()
    assert view.md_widget.btn_save.isVisible()
    assert view.md_widget.btn_mode_live.isVisible()
    assert not view.md_widget.external_preview_badge.isVisible()

    view.stop()
    host.jobs.shutdown()
    host.close()
    qapp.processEvents()
