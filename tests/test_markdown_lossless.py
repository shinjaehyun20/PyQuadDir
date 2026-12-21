# File: tests/test_markdown_lossless.py
"""T2.0a 무손실 마크다운 블록 토크나이저, 부분 역반영, 선백업·충돌 가드 및 오프라인 에셋 단위 테스트."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pyquaddir_md_assets as md_assets
from pyquaddir_markdown_viewer import (
    UTF8_BOM,
    BlockKind,
    FileConflictError,
    LosslessMarkdownDocument,
)

COMPOSITE_LINES: tuple[str, ...] = (
    "---",
    "title: WorkDesk 아키텍처 명세",
    "version: 2.0",
    "tags: [local-only, mermaid]",
    "---",
    "",
    "# 1. 통합 마크다운 뷰어 개요",
    "",
    "렌더링된 문서에서 **클릭 즉시 인라인 편집**을 지원하며 미수정 블록을 100% 보존합니다.",
    "",
    "| Task ID | 상태 | 담당 모듈 |",
    "| :--- | :---: | ---: |",
    "| T2.0a | 대기 | pyquaddir_markdown_viewer.py |",
    "| T2.0b | 계획 | pyquaddir_viewer.py |",
    "",
    "```mermaid",
    "sequenceDiagram",
    "    participant User as 사용자",
    "    participant View as 라이브뷰어",
    "    User->>View: 다이어그램 클릭 편집",
    "    View-->>User: 즉시 SVG 재렌더링",
    "```",
    "",
    "```python",
    "# 코드 내부의 # 제목 기호나 | 파이프가 오인 파싱되지 않아야 함",
    "def calc(a: int, b: int) -> int:",
    "    return a | b",
    "```",
    "",
    "- [ ] 무손실 블록 파서 검증",
    "* [x] 오프라인 CSS 토큰 정의",
    "  - 중첩 세부 항목 유지",
    "",
    "> 외부 네트워크 호출 없이 로컬에서만 안전하게 동작합니다.",
    "> 두 번째 인용 줄도 함께 유지됩니다.",
    "",
)


def _build_sample_markdown(newline: str) -> str:
    return newline.join(COMPOSITE_LINES)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestLosslessMarkdownEngine(unittest.TestCase):
    """무손실 파싱·역반영·원자적 저장 및 오프라인 에셋 무결성 검증."""

    def test_01_identity_and_unmodified_save_lf_and_crlf(self) -> None:
        cases = (
            ("sample_lf.md", "\n", False),
            ("sample_crlf.md", "\r\n", False),
            ("sample_bom_crlf.md", "\r\n", True),
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            bak_dir = tmp_dir / "backups"

            for filename, nl, use_bom in cases:
                with self.subTest(filename=filename, newline=repr(nl), bom=use_bom):
                    raw_str = _build_sample_markdown(nl)
                    raw_bytes = (UTF8_BOM if use_bom else b"") + raw_str.encode("utf-8")
                    expected_sha = _sha256_bytes(raw_bytes)

                    md_file = tmp_dir / filename
                    md_file.write_bytes(raw_bytes)

                    doc = LosslessMarkdownDocument.from_file(md_file)
                    self.assertEqual(doc.newline, nl)
                    self.assertEqual(doc.has_bom, use_bom)
                    self.assertFalse(doc.is_dirty)

                    kinds = [b.kind for b in doc.blocks]
                    self.assertEqual(
                        kinds,
                        [
                            BlockKind.FRONTMATTER,
                            BlockKind.ATX_HEADING,
                            BlockKind.PARAGRAPH,
                            BlockKind.GFM_TABLE,
                            BlockKind.FENCED_MERMAID,
                            BlockKind.FENCED_CODE,
                            BlockKind.LIST_BLOCK,
                            BlockKind.BLOCKQUOTE,
                        ],
                    )

                    out_path = tmp_dir / f"saved_{filename}"
                    res = doc.save_atomic(target_path=out_path, backup_dir=bak_dir)
                    self.assertEqual(res["sha256"], expected_sha)
                    self.assertEqual(out_path.read_bytes(), raw_bytes)

    def test_02_table_cell_patch_preserves_other_blocks_and_newlines(self) -> None:
        for nl in ("\n", "\r\n"):
            with self.subTest(newline=repr(nl)):
                doc = LosslessMarkdownDocument.from_text(_build_sample_markdown(nl))
                before_slices = {b.block_id: b.raw_slice for b in doc.blocks}

                tbl_block = next(b for b in doc.blocks if b.kind == BlockKind.GFM_TABLE)
                doc.update_table_cell(tbl_block.block_id, row_index=1, col_index=1, new_value="진행 중")

                self.assertTrue(tbl_block.dirty)
                for b in doc.blocks:
                    if b.block_id != tbl_block.block_id:
                        self.assertFalse(b.dirty)
                        self.assertEqual(b.raw_slice, before_slices[b.block_id])

                tbl_lines = tbl_block.raw_slice.splitlines(keepends=True)
                self.assertEqual(tbl_lines[0], f"| Task ID | 상태 | 담당 모듈 |{nl}")
                self.assertEqual(tbl_lines[1], f"| :--- | :---: | ---: |{nl}")
                self.assertEqual(tbl_lines[2], f"| T2.0a | 진행 중 | pyquaddir_markdown_viewer.py |{nl}")
                self.assertEqual(tbl_lines[3], f"| T2.0b | 계획 | pyquaddir_viewer.py |{nl}")

                rendered = doc.render_text()
                if nl == "\r\n":
                    self.assertEqual(rendered.count("\n"), rendered.count("\r\n"))
                else:
                    self.assertNotIn("\r\n", rendered)

    def test_03_mermaid_patch_preserves_fences_and_siblings(self) -> None:
        for nl in ("\n", "\r\n"):
            with self.subTest(newline=repr(nl)):
                doc = LosslessMarkdownDocument.from_text(_build_sample_markdown(nl))
                before_slices = {b.block_id: b.raw_slice for b in doc.blocks}

                mm_block = next(b for b in doc.blocks if b.kind == BlockKind.FENCED_MERMAID)
                new_code = "flowchart LR\n    A[클릭] --> B[즉시 편집]"
                doc.update_mermaid_block(mm_block.block_id, new_code)

                self.assertTrue(mm_block.dirty)
                expected_slice = (
                    f"```mermaid{nl}"
                    f"flowchart LR{nl}"
                    f"    A[클릭] --> B[즉시 편집]{nl}"
                    f"```{nl}"
                    f"{nl}"
                )
                self.assertEqual(mm_block.raw_slice, expected_slice)

                for b in doc.blocks:
                    if b.block_id != mm_block.block_id:
                        self.assertFalse(b.dirty)
                        self.assertEqual(b.raw_slice, before_slices[b.block_id])

    def test_04_checkbox_toggle_and_roundtrip(self) -> None:
        for nl in ("\n", "\r\n"):
            with self.subTest(newline=repr(nl)):
                original = _build_sample_markdown(nl)
                doc = LosslessMarkdownDocument.from_text(original)
                lst_block = next(b for b in doc.blocks if b.kind == BlockKind.LIST_BLOCK)

                doc.toggle_task_checkbox(lst_block.block_id, line_offset=0)
                doc.toggle_task_checkbox(lst_block.block_id, line_offset=1)

                lines = lst_block.raw_slice.splitlines()
                self.assertEqual(lines[0], "- [x] 무손실 블록 파서 검증")
                self.assertEqual(lines[1], "* [ ] 오프라인 CSS 토큰 정의")
                self.assertEqual(lines[2], "  - 중첩 세부 항목 유지")

                doc.toggle_task_checkbox(lst_block.block_id, line_offset=0)
                doc.toggle_task_checkbox(lst_block.block_id, line_offset=1)
                self.assertEqual(doc.render_text(), original)

    def test_05_backup_verification_and_external_conflict_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            bak_dir = tmp_dir / "bak"
            md_path = tmp_dir / "doc.md"

            initial_bytes = _build_sample_markdown("\r\n").encode("utf-8")
            initial_sha = _sha256_bytes(initial_bytes)
            md_path.write_bytes(initial_bytes)

            doc = LosslessMarkdownDocument.from_file(md_path)
            heading = next(b for b in doc.blocks if b.kind == BlockKind.ATX_HEADING)
            doc.update_block_raw(heading.block_id, "# 1. 수정된 제목")

            save_info = doc.save_atomic(backup_dir=bak_dir)
            bak_path = save_info["backup_path"]
            self.assertIsNotNone(bak_path)
            assert isinstance(bak_path, Path)
            self.assertTrue(bak_path.is_file())
            self.assertTrue(bak_path.name.startswith("doc.md.") and bak_path.name.endswith(".bak"))
            self.assertEqual(_sha256_bytes(bak_path.read_bytes()), initial_sha)
            self.assertFalse(doc.is_dirty)

            external_bytes = b"# External concurrent modification\r\n"
            md_path.write_bytes(external_bytes)

            doc.update_block_raw(heading.block_id, "# 1. 충돌 시도 제목")
            with self.assertRaises(FileConflictError):
                doc.save_atomic(backup_dir=bak_dir, check_conflict=True)

            self.assertEqual(md_path.read_bytes(), external_bytes)

    def test_06_zero_external_cdn_and_offline_assets(self) -> None:
        forbidden_domains = (
            "cdn.jsdelivr.net",
            "unpkg.com",
            "cdnjs.cloudflare.com",
            "googleapis.com",
            "http://",
            "https://",
        )
        target_modules = (
            PROJECT_ROOT / "pyquaddir_markdown_viewer.py",
            PROJECT_ROOT / "pyquaddir_md_assets.py",
        )

        for mod_path in target_modules:
            self.assertTrue(mod_path.is_file(), f"대상 모듈 파일 없음: {mod_path}")
            source_text = mod_path.read_text(encoding="utf-8")
            for token in forbidden_domains:
                self.assertNotIn(
                    token,
                    source_text,
                    f"{mod_path.name} 내부에서 외부 네트워크 토큰 감지: {token}",
                )

        dark_css = md_assets.build_editorial_css("dark")
        light_css = md_assets.build_editorial_css("light")
        self.assertIn("#111318", dark_css)
        self.assertIn("#F3F5F8", light_css)
        self.assertIn("Pretendard", dark_css)
        self.assertIn("connect-src 'none'", md_assets.get_csp_header())

        with tempfile.TemporaryDirectory() as tmp:
            empty_dir = Path(tmp)
            self.assertIsNone(md_assets.resolve_local_mermaid_js([empty_dir]))
            dummy_js = empty_dir / "mermaid.min.js"
            dummy_js.write_text("/* local offline bundle */", encoding="utf-8")
            self.assertEqual(md_assets.resolve_local_mermaid_js([empty_dir]), dummy_js.resolve())


if __name__ == "__main__":
    unittest.main(verbosity=2)
