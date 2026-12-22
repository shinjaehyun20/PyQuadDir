# File: pyquaddir_markdown_viewer.py
"""무손실 슬라이스 기반 마크다운 블록 토크나이저, 부분 역반영(Dirty-Only Patch) 및 원자적 저장 코어."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

UTF8_BOM = b"\xef\xbb\xbf"

_FRONTMATTER_OPEN_RE = re.compile(r"^-{3}[ \t]*$")
_FRONTMATTER_CLOSE_RE = re.compile(r"^(?:-{3}|\.{3})[ \t]*$")
_FENCE_OPEN_RE = re.compile(r"^([ \t]{0,3})(`{3,}|~{3,})([ \t]*([^\r\n`~]*))$")
_ATX_HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+.*|[ \t]*)$")
_BLOCKQUOTE_RE = re.compile(r"^[ \t]{0,3}>")
_LIST_ITEM_RE = re.compile(r"^([ \t]*)(?:[-*+]|\d+[.)])[ \t]+")
_TASK_CHECKBOX_RE = re.compile(r"^([ \t]*(?:[-*+]|\d+[.)])[ \t]+\[)([ xX])(\])")
_UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")
_TABLE_DELIMITER_CELL_RE = re.compile(r"^:?-{3,}:?$")


class FileConflictError(RuntimeError):
    """저장 직전 디스크 기준 파일이 외부 프로세스에 의해 변경되었을 때 발생하는 예외."""


class BlockKind(str, Enum):
    """무손실 마크다운 슬라이스 8종 블록 분류."""

    FRONTMATTER = "FRONTMATTER"
    FENCED_MERMAID = "FENCED_MERMAID"
    FENCED_CODE = "FENCED_CODE"
    GFM_TABLE = "GFM_TABLE"
    ATX_HEADING = "ATX_HEADING"
    LIST_BLOCK = "LIST_BLOCK"
    BLOCKQUOTE = "BLOCKQUOTE"
    PARAGRAPH = "PARAGRAPH"


@dataclass
class MarkdownBlock:
    """개별 마크다운 블록 슬라이스 및 오프셋·더티 상태 모델."""

    block_id: str
    kind: BlockKind
    raw_slice: str
    start_offset: int
    end_offset: int
    dirty: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


def _strip_line_ending(line: str) -> tuple[str, str]:
    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    if line.endswith("\r"):
        return line[:-1], "\r"
    return line, ""


def _is_blank_line(line: str) -> bool:
    content, _ = _strip_line_ending(line)
    return content.strip() == ""


def _detect_dominant_newline(raw_text: str) -> str:
    crlf_count = raw_text.count("\r\n")
    lf_only_count = raw_text.count("\n") - crlf_count
    if crlf_count > 0 and crlf_count >= lf_only_count:
        return "\r\n"
    return "\n"


def _normalize_newlines(text: str, newline: str) -> str:
    unified = text.replace("\r\n", "\n").replace("\r", "\n")
    if newline == "\n":
        return unified
    return unified.replace("\n", newline)


def _is_closing_fence(line: str, fence_char: str, min_len: int) -> bool:
    content, _ = _strip_line_ending(line)
    stripped_left = content.lstrip(" \t")
    indent_width = len(content) - len(stripped_left)
    if indent_width > 3:
        return False
    run_len = 0
    for ch in stripped_left:
        if ch == fence_char:
            run_len += 1
        else:
            break
    if run_len < min_len:
        return False
    return stripped_left[run_len:].strip() == ""


def _locate_table_cell_spans(content: str) -> list[tuple[int, int]]:
    """한 줄의 GFM 표 행에서 각 셀의 (start_idx, end_idx) 문자 구간 리스트를 반환한다."""
    pipes = [m.start() for m in _UNESCAPED_PIPE_RE.finditer(content)]
    if not pipes:
        return []

    lstripped = content.lstrip(" \t")
    lead_ws_len = len(content) - len(lstripped)
    has_leading_pipe = bool(lstripped) and pipes[0] == lead_ws_len

    rstripped = content.rstrip(" \t")
    has_trailing_pipe = bool(rstripped) and pipes[-1] == len(rstripped) - 1

    boundaries: list[int] = []
    if not has_leading_pipe:
        boundaries.append(-1)
    boundaries.extend(pipes)
    if not has_trailing_pipe:
        boundaries.append(len(content))

    spans: list[tuple[int, int]] = []
    for idx in range(len(boundaries) - 1):
        start = 0 if boundaries[idx] == -1 else boundaries[idx] + 1
        end = boundaries[idx + 1]
        spans.append((start, end))
    return spans


def _is_table_delimiter_line(line: str) -> bool:
    content, _ = _strip_line_ending(line)
    if "|" not in content:
        return False
    spans = _locate_table_cell_spans(content)
    if not spans:
        return False
    for start, end in spans:
        cell_txt = content[start:end].strip()
        if not _TABLE_DELIMITER_CELL_RE.match(cell_txt):
            return False
    return True


def _is_table_row_candidate(line: str) -> bool:
    if _is_blank_line(line):
        return False
    content, _ = _strip_line_ending(line)
    if _FENCE_OPEN_RE.match(content) or _ATX_HEADING_RE.match(content) or _BLOCKQUOTE_RE.match(content):
        return False
    return bool(_UNESCAPED_PIPE_RE.search(content))


def _replace_single_table_cell(line: str, col_index: int, new_value: str) -> str:
    """표 행의 지정 열 1개만 교체하고 나머지 열·외곽 파이프·공백·개행을 그대로 보존한다."""
    content, ending = _strip_line_ending(line)
    spans = _locate_table_cell_spans(content)
    if col_index < 0 or col_index >= len(spans):
        raise IndexError(f"Table column index out of range: {col_index} (columns={len(spans)})")

    start, end = spans[col_index]
    old_cell = content[start:end]

    if old_cell.strip() == "":
        leading_ws = " "
        trailing_ws = " "
    else:
        lead_len = len(old_cell) - len(old_cell.lstrip(" \t"))
        trail_len = len(old_cell) - len(old_cell.rstrip(" \t"))
        leading_ws = old_cell[:lead_len] if lead_len > 0 else ""
        trailing_ws = old_cell[len(old_cell) - trail_len :] if trail_len > 0 else ""

    sanitized_val = new_value.replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    new_cell = f"{leading_ws}{sanitized_val}{trailing_ws}"
    return content[:start] + new_cell + content[end:] + ending


def _consume_trailing_blanks(lines: list[str], idx: int) -> tuple[str, int]:
    start = idx
    n = len(lines)
    while idx < n and _is_blank_line(lines[idx]):
        idx += 1
    return "".join(lines[start:idx]), idx


def _starts_special_block(lines: list[str], idx: int) -> bool:
    line = lines[idx]
    if _is_blank_line(line):
        return True
    content, _ = _strip_line_ending(line)
    if _FENCE_OPEN_RE.match(content):
        return True
    if _ATX_HEADING_RE.match(content):
        return True
    if _BLOCKQUOTE_RE.match(content):
        return True
    if _LIST_ITEM_RE.match(content):
        return True
    if idx + 1 < len(lines) and _is_table_row_candidate(line) and _is_table_delimiter_line(lines[idx + 1]):
        return True
    return False


def _tokenize_lossless(raw_text: str) -> list[MarkdownBlock]:
    if not raw_text:
        return []

    lines = raw_text.splitlines(keepends=True)
    n = len(lines)
    idx = 0
    cursor_offset = 0
    seq = 1
    blocks: list[MarkdownBlock] = []

    def _emit(
        kind: BlockKind,
        body_str: str,
        trailing_blank: str,
        extra_meta: dict[str, Any] | None = None,
    ) -> None:
        nonlocal cursor_offset, seq
        full_slice = body_str + trailing_blank
        meta: dict[str, Any] = {"trailing_blank": trailing_blank}
        if extra_meta:
            meta.update(extra_meta)
        blk = MarkdownBlock(
            block_id=f"b_{seq:04d}",
            kind=kind,
            raw_slice=full_slice,
            start_offset=cursor_offset,
            end_offset=cursor_offset + len(full_slice),
            dirty=False,
            meta=meta,
        )
        blocks.append(blk)
        cursor_offset += len(full_slice)
        seq += 1

    # 1. 파일 0번 오프셋 YAML 프론트매터 검사
    if n >= 2 and _FRONTMATTER_OPEN_RE.match(_strip_line_ending(lines[0])[0]):
        close_idx: int | None = None
        for k in range(1, n):
            if _FRONTMATTER_CLOSE_RE.match(_strip_line_ending(lines[k])[0]):
                close_idx = k
                break
        if close_idx is not None:
            fm_body = "".join(lines[0 : close_idx + 1])
            trailing, next_idx = _consume_trailing_blanks(lines, close_idx + 1)
            _emit(
                BlockKind.FRONTMATTER,
                fm_body,
                trailing,
                {
                    "open_line": lines[0],
                    "close_line": lines[close_idx],
                },
            )
            idx = next_idx

    # 파일 최상단이 빈 줄로 시작하는 경우 무손실 보존
    if idx < n and _is_blank_line(lines[idx]):
        leading_blanks, idx = _consume_trailing_blanks(lines, idx)
        _emit(BlockKind.PARAGRAPH, leading_blanks, "", {"leading_blank_only": True})

    while idx < n:
        line = lines[idx]
        content, _ = _strip_line_ending(line)

        # 2. Fenced Code / Fenced Mermaid
        fence_match = _FENCE_OPEN_RE.match(content)
        if fence_match:
            fence_seq = fence_match.group(2)
            fence_char = fence_seq[0]
            min_fence_len = len(fence_seq)
            info_str = fence_match.group(4).strip()
            lang = info_str.split()[0].lower() if info_str else ""

            open_line = line
            scan = idx + 1
            close_idx = None
            while scan < n:
                if _is_closing_fence(lines[scan], fence_char, min_fence_len):
                    close_idx = scan
                    break
                scan += 1

            if close_idx is not None:
                inner_body = "".join(lines[idx + 1 : close_idx])
                close_line = lines[close_idx]
                full_fence_body = open_line + inner_body + close_line
                trailing, next_idx = _consume_trailing_blanks(lines, close_idx + 1)
            else:
                inner_body = "".join(lines[idx + 1 : n])
                close_line = ""
                full_fence_body = open_line + inner_body
                trailing = ""
                next_idx = n

            kind = BlockKind.FENCED_MERMAID if lang == "mermaid" else BlockKind.FENCED_CODE
            _emit(
                kind,
                full_fence_body,
                trailing,
                {
                    "language": lang,
                    "open_line": open_line,
                    "inner_body": inner_body,
                    "close_line": close_line,
                },
            )
            idx = next_idx
            continue

        # 3. ATX Heading
        heading_match = _ATX_HEADING_RE.match(content)
        if heading_match:
            level = len(heading_match.group(1))
            trailing, next_idx = _consume_trailing_blanks(lines, idx + 1)
            _emit(BlockKind.ATX_HEADING, line, trailing, {"level": level})
            idx = next_idx
            continue

        # 4. GFM Table (헤더 + 구분선 + 연속 데이터 행)
        if idx + 1 < n and _is_table_row_candidate(line) and _is_table_delimiter_line(lines[idx + 1]):
            tbl_end = idx + 2
            while tbl_end < n and _is_table_row_candidate(lines[tbl_end]):
                tbl_end += 1
            tbl_body = "".join(lines[idx:tbl_end])
            trailing, next_idx = _consume_trailing_blanks(lines, tbl_end)
            _emit(
                BlockKind.GFM_TABLE,
                tbl_body,
                trailing,
                {"row_count": tbl_end - idx - 1},
            )
            idx = next_idx
            continue

        # 5. Blockquote
        if _BLOCKQUOTE_RE.match(content):
            bq_end = idx + 1
            while (
                bq_end < n
                and not _is_blank_line(lines[bq_end])
                and _BLOCKQUOTE_RE.match(_strip_line_ending(lines[bq_end])[0])
            ):
                bq_end += 1
            bq_body = "".join(lines[idx:bq_end])
            trailing, next_idx = _consume_trailing_blanks(lines, bq_end)
            _emit(BlockKind.BLOCKQUOTE, bq_body, trailing)
            idx = next_idx
            continue

        # 6. List Block (연속 목록 항목 및 들여쓰기 보조 줄)
        if _LIST_ITEM_RE.match(content):
            list_end = idx + 1
            while list_end < n:
                next_line = lines[list_end]
                if _is_blank_line(next_line):
                    break
                next_content, _ = _strip_line_ending(next_line)
                if _LIST_ITEM_RE.match(next_content) or next_content.startswith(("  ", "\t")):
                    if _FENCE_OPEN_RE.match(next_content) or _ATX_HEADING_RE.match(next_content):
                        break
                    list_end += 1
                else:
                    break
            list_body = "".join(lines[idx:list_end])
            trailing, next_idx = _consume_trailing_blanks(lines, list_end)
            _emit(BlockKind.LIST_BLOCK, list_body, trailing)
            idx = next_idx
            continue

        # 7. Paragraph
        para_end = idx + 1
        while para_end < n and not _starts_special_block(lines, para_end):
            para_end += 1
        para_body = "".join(lines[idx:para_end])
        trailing, next_idx = _consume_trailing_blanks(lines, para_end)
        _emit(BlockKind.PARAGRAPH, para_body, trailing)
        idx = next_idx

    return blocks


def _resolve_default_backup_dir() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
    if local_appdata:
        return Path(local_appdata) / "WorkDesk" / "md_backups"
    return Path(tempfile.gettempdir()) / "pyquaddir_md_backups"


class LosslessMarkdownDocument:
    """BOM·CRLF/LF 보존 및 더티 블록 한정 역반영을 보장하는 마크다운 문서 컨테이너."""

    def __init__(
        self,
        raw_text: str,
        blocks: list[MarkdownBlock],
        encoding: str = "utf-8",
        has_bom: bool = False,
        newline: str = "\n",
        source_path: Path | None = None,
        disk_sha256: str | None = None,
        disk_mtime_ns: int | None = None,
    ) -> None:
        self.original_text = raw_text
        self.blocks = blocks
        self.encoding = encoding
        self.has_bom = has_bom
        self.newline = newline
        self.source_path = source_path
        self._disk_sha256 = disk_sha256
        self._disk_mtime_ns = disk_mtime_ns

        reconstructed = "".join(b.raw_slice for b in self.blocks)
        if reconstructed != self.original_text:
            raise AssertionError("초기 마크다운 토크나이징 무손실 항등식 검증에 실패했습니다.")

    @classmethod
    def from_text(
        cls,
        raw_text: str,
        encoding: str = "utf-8",
        has_bom: bool = False,
        path: Path | str | None = None,
    ) -> LosslessMarkdownDocument:
        newline = _detect_dominant_newline(raw_text)
        blocks = _tokenize_lossless(raw_text)
        resolved_path = Path(path).resolve() if path is not None else None
        return cls(
            raw_text=raw_text,
            blocks=blocks,
            encoding=encoding,
            has_bom=has_bom,
            newline=newline,
            source_path=resolved_path,
        )

    @classmethod
    def from_file(cls, path: Path | str) -> LosslessMarkdownDocument:
        file_path = Path(path).expanduser().resolve()
        raw_bytes = file_path.read_bytes()
        stat_info = file_path.stat()
        disk_sha = hashlib.sha256(raw_bytes).hexdigest()

        has_bom = raw_bytes.startswith(UTF8_BOM)
        body_bytes = raw_bytes[len(UTF8_BOM) :] if has_bom else raw_bytes
        raw_text = body_bytes.decode("utf-8")

        newline = _detect_dominant_newline(raw_text)
        blocks = _tokenize_lossless(raw_text)
        return cls(
            raw_text=raw_text,
            blocks=blocks,
            encoding="utf-8",
            has_bom=has_bom,
            newline=newline,
            source_path=file_path,
            disk_sha256=disk_sha,
            disk_mtime_ns=stat_info.st_mtime_ns,
        )

    @property
    def is_dirty(self) -> bool:
        return any(b.dirty for b in self.blocks)

    def get_block(self, block_id: str) -> MarkdownBlock:
        for blk in self.blocks:
            if blk.block_id == block_id:
                return blk
        raise KeyError(f"존재하지 않는 block_id입니다: {block_id}")

    def _recompute_offsets(self) -> None:
        cursor = 0
        for blk in self.blocks:
            blk.start_offset = cursor
            cursor += len(blk.raw_slice)
            blk.end_offset = cursor

    def render_text(self) -> str:
        """미수정 블록(dirty=False)은 최초 raw_slice를 그대로 이어 붙여 불필요한 diff를 차단한다."""
        return "".join(b.raw_slice for b in self.blocks)

    def encode_bytes(self) -> bytes:
        text_bytes = self.render_text().encode(self.encoding)
        return (UTF8_BOM + text_bytes) if self.has_bom else text_bytes

    def update_block_raw(self, block_id: str, new_body: str) -> MarkdownBlock:
        """블록 본문을 갱신하되 문서 개행 방식(CRLF/LF)과 후행 빈 줄 간격을 그대로 유지한다."""
        blk = self.get_block(block_id)
        trailing = str(blk.meta.get("trailing_blank") or "")
        old_body_len = len(blk.raw_slice) - len(trailing)
        old_body = blk.raw_slice[:old_body_len]
        had_body_newline = old_body.endswith(("\r\n", "\n", "\r"))

        normalized = _normalize_newlines(new_body, self.newline)
        if trailing and normalized.endswith(trailing):
            updated_slice = normalized
        else:
            normalized_stripped = normalized.rstrip("\r\n")
            if had_body_newline:
                updated_slice = normalized_stripped + self.newline + trailing
            else:
                updated_slice = normalized_stripped + trailing

        if updated_slice != blk.raw_slice:
            blk.raw_slice = updated_slice
            blk.dirty = True
            self._recompute_offsets()
        return blk

    def update_mermaid_block(self, block_id: str, new_diagram_code: str) -> MarkdownBlock:
        """열림·닫힘 펜스 문자열과 후행 빈 줄은 유지하고 내부 Mermaid 본문만 교체한다."""
        blk = self.get_block(block_id)
        if blk.kind != BlockKind.FENCED_MERMAID:
            raise ValueError(f"FENCED_MERMAID 블록이 아닙니다: {block_id} ({blk.kind})")

        open_line = str(blk.meta.get("open_line") or f"```mermaid{self.newline}")
        close_line = str(blk.meta.get("close_line") or "")
        trailing = str(blk.meta.get("trailing_blank") or "")

        inner = _normalize_newlines(new_diagram_code, self.newline)
        if close_line and inner and not inner.endswith(self.newline):
            inner += self.newline

        updated_slice = open_line + inner + close_line + trailing
        if updated_slice != blk.raw_slice:
            blk.raw_slice = updated_slice
            blk.meta["inner_body"] = inner
            blk.dirty = True
            self._recompute_offsets()
        return blk

    def update_table_cell(
        self,
        block_id: str,
        row_index: int,
        col_index: int,
        new_value: str,
    ) -> MarkdownBlock:
        """GFM 표의 단일 셀만 교체한다 (row_index=0 헤더, 1 이상은 데이터 행, 정렬 구분선 보존)."""
        blk = self.get_block(block_id)
        if blk.kind != BlockKind.GFM_TABLE:
            raise ValueError(f"GFM_TABLE 블록이 아닙니다: {block_id} ({blk.kind})")
        if row_index < 0:
            raise IndexError(f"row_index는 0 이상이어야 합니다: {row_index}")

        trailing = str(blk.meta.get("trailing_blank") or "")
        body_len = len(blk.raw_slice) - len(trailing)
        table_body = blk.raw_slice[:body_len]
        table_lines = table_body.splitlines(keepends=True)

        target_line_idx = 0 if row_index == 0 else row_index + 1
        if target_line_idx >= len(table_lines):
            raise IndexError(
                f"표 행 범위를 벗어났습니다: row_index={row_index} (총 데이터 행={max(0, len(table_lines) - 2)})"
            )

        replaced_line = _replace_single_table_cell(table_lines[target_line_idx], col_index, new_value)
        if replaced_line != table_lines[target_line_idx]:
            table_lines[target_line_idx] = replaced_line
            blk.raw_slice = "".join(table_lines) + trailing
            blk.dirty = True
            self._recompute_offsets()
        return blk

    def toggle_task_checkbox(self, block_id: str, line_offset: int = 0) -> MarkdownBlock:
        """체크리스트 항목의 대괄호 내부 1글자('[ ]' <-> '[x]')만 토글하고 모든 공백을 보존한다."""
        blk = self.get_block(block_id)
        if blk.kind != BlockKind.LIST_BLOCK:
            raise ValueError(f"LIST_BLOCK 블록이 아닙니다: {block_id} ({blk.kind})")

        trailing = str(blk.meta.get("trailing_blank") or "")
        body_len = len(blk.raw_slice) - len(trailing)
        list_lines = blk.raw_slice[:body_len].splitlines(keepends=True)

        if line_offset < 0 or line_offset >= len(list_lines):
            raise IndexError(f"목록 줄 오프셋 범위를 벗어났습니다: {line_offset} (줄 수={len(list_lines)})")

        target_line = list_lines[line_offset]
        content, ending = _strip_line_ending(target_line)
        match = _TASK_CHECKBOX_RE.match(content)
        if not match:
            raise ValueError(f"지정된 줄({line_offset})에 체크박스 패턴이 없습니다: {content!r}")

        current_mark = match.group(2)
        next_mark = " " if current_mark in ("x", "X") else "x"
        toggled_content = content[: match.start(2)] + next_mark + content[match.end(2) :]
        list_lines[line_offset] = toggled_content + ending

        blk.raw_slice = "".join(list_lines) + trailing
        blk.dirty = True
        self._recompute_offsets()
        return blk

    def _create_verified_backup(self, existing_file: Path, backup_dir: Path) -> Path:
        backup_dir.mkdir(parents=True, exist_ok=True)
        existing_bytes = existing_file.read_bytes()
        expected_sha = hashlib.sha256(existing_bytes).hexdigest()

        base_ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        candidate = backup_dir / f"{existing_file.name}.{base_ts}.bak"
        seq = 1
        while candidate.exists():
            candidate = backup_dir / f"{existing_file.name}.{base_ts}_{seq:02d}.bak"
            seq += 1

        tmp_bak: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=backup_dir,
                prefix=f".{candidate.name}.",
                suffix=".tmp",
                delete=False,
            ) as fp:
                tmp_bak = Path(fp.name)
                fp.write(existing_bytes)
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(tmp_bak, candidate)
        except Exception:
            if tmp_bak is not None:
                tmp_bak.unlink(missing_ok=True)
            raise

        actual_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            raise RuntimeError(f"선백업 SHA-256 일치 검증 실패: {candidate}")
        return candidate

    def save_atomic(
        self,
        target_path: Path | str | None = None,
        backup_dir: Path | str | None = None,
        check_conflict: bool = True,
    ) -> dict[str, Any]:
        """충돌 검사 및 .bak 선백업 검증을 거친 뒤 임시 파일 교체 방식으로 원자적 저장한다."""
        dest = Path(target_path).expanduser().resolve() if target_path is not None else self.source_path
        if dest is None:
            raise ValueError("저장할 대상 경로(target_path)가 지정되지 않았습니다.")

        if check_conflict and self.source_path is not None and dest == self.source_path and dest.is_file():
            curr_stat = dest.stat()
            curr_bytes = dest.read_bytes()
            curr_sha = hashlib.sha256(curr_bytes).hexdigest()
            if self._disk_sha256 is not None and curr_sha != self._disk_sha256:
                raise FileConflictError(
                    f"외부 수정 충돌 감지: 로드 이후 파일 내용이 변경되었습니다 "
                    f"(expected_sha={self._disk_sha256[:12]}, current_sha={curr_sha[:12]}, "
                    f"mtime_ns={curr_stat.st_mtime_ns})."
                )
            if (
                self._disk_mtime_ns is not None
                and curr_stat.st_mtime_ns != self._disk_mtime_ns
                and curr_sha != self._disk_sha256
            ):
                raise FileConflictError(f"외부 수정 시각 충돌 감지: {dest}")

        backup_path: Path | None = None
        if dest.is_file():
            resolved_backup_dir = (
                Path(backup_dir).expanduser().resolve()
                if backup_dir is not None
                else _resolve_default_backup_dir()
            )
            backup_path = self._create_verified_backup(dest, resolved_backup_dir)

        out_bytes = self.encode_bytes()
        dest.parent.mkdir(parents=True, exist_ok=True)

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=dest.parent,
                prefix=f".{dest.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(out_bytes)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, dest)
        except Exception:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            raise

        new_sha = hashlib.sha256(out_bytes).hexdigest()
        new_stat = dest.stat()
        self.source_path = dest
        self.original_text = self.render_text()
        self._disk_sha256 = new_sha
        self._disk_mtime_ns = new_stat.st_mtime_ns
        for blk in self.blocks:
            blk.dirty = False

        return {
            "target_path": dest,
            "backup_path": backup_path,
            "sha256": new_sha,
            "bytes_written": len(out_bytes),
        }


# File: pyquaddir_markdown_viewer.py (T2.0b UI Extension — Append below LosslessMarkdownDocument)
import html
from collections.abc import Callable

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, QSignalBlocker, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pyquaddir_md_assets import EDITORIAL_PALETTES, resolve_local_mermaid_js

_MD_FONT_FAMILIES_SANS: tuple[str, ...] = (
    "Pretendard Variable",
    "Pretendard",
    "Malgun Gothic",
    "Segoe UI",
)
_MD_FONT_FAMILIES_MONO: tuple[str, ...] = (
    "JetBrains Mono",
    "Consolas",
    "Malgun Gothic",
)

_HEADING_PIXEL_SIZES: dict[int, int] = {
    1: 24,
    2: 20,
    3: 17,
    4: 15,
    5: 14,
    6: 13,
}

_INLINE_CODE_RE = re.compile(r"`([^`\r\n]+)`")
_INLINE_BOLD_RE = re.compile(r"\*\*([^\*\r\n]+)\*\*")
_INLINE_ITALIC_RE = re.compile(r"(?<!\*)\*([^\*\r\n]+)\*(?!\*)")
_INLINE_STRIKE_RE = re.compile(r"~~([^~\r\n]+)~~")
_INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")

_SEQ_PARTICIPANT_RE = re.compile(
    r"^(?:participant|actor)\s+([A-Za-z0-9_\-\uAC00-\uD7A3]+)(?:\s+as\s+(.+))?$",
    re.IGNORECASE,
)
_SEQ_MESSAGE_RE = re.compile(
    r"^([A-Za-z0-9_\-\uAC00-\uD7A3]+?)\s*(-->>|->>|-->|->|--x|-x)\s*([A-Za-z0-9_\-\uAC00-\uD7A3]+?)\s*:\s*(.*)$"
)
_FLOW_EDGE_RE = re.compile(
    r"^(.+?)\s*(-->|-\.->|==>|--)(\s*\|([^|]*)\|\s*)?(.+)$"
)
_FLOW_NODE_TOKEN_RE = re.compile(
    r"^([A-Za-z0-9_\-\uAC00-\uD7A3]+)(?:\s*(?:\[\"([^\"]*)\"\]|\[([^\]]*)\]|\(\"([^\"]*)\"\)|\(([^)]*)\)|\{\"([^\"]*)\"\}|\{([^}]*)\}))?$"
)


def _palette_for(dark: bool) -> dict[str, str]:
    return dict(EDITORIAL_PALETTES["dark" if dark else "light"])


def _block_body_without_trailing(block: MarkdownBlock) -> str:
    trailing = str(block.meta.get("trailing_blank") or "")
    body_len = max(0, len(block.raw_slice) - len(trailing))
    return block.raw_slice[:body_len].rstrip("\r\n")


def _render_inline_markdown_html(raw_text: str, palette: dict[str, str]) -> str:
    """외부 리소스 없이 인라인 마크다운을 안전한 Qt RichText HTML로 변환한다."""
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        escaped_code = html.escape(match.group(1))
        styled = (
            f'<code style="background-color:{palette["bg_elevated"]}; '
            f'color:{palette["text_primary"]}; '
            f'font-family:Consolas,\'Malgun Gothic\',monospace; '
            f'padding:1px 4px;">{escaped_code}</code>'
        )
        code_tokens.append(styled)
        return f"\x00CODE{idx}\x00"

    working = _INLINE_CODE_RE.sub(_stash_code, raw_text)
    escaped = html.escape(working)

    escaped = _INLINE_LINK_RE.sub(
        lambda m: f'<span style="color:{palette["accent_primary"]}; text-decoration:underline;">{m.group(1)}</span>',
        escaped,
    )
    escaped = _INLINE_BOLD_RE.sub(r"<b>\1</b>", escaped)
    escaped = _INLINE_ITALIC_RE.sub(r"<i>\1</i>", escaped)
    escaped = _INLINE_STRIKE_RE.sub(r"<s>\1</s>", escaped)
    escaped = escaped.replace("\n", "<br/>")

    for idx, token_html in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", token_html)
    return escaped


def _parse_gfm_table_cells(block: MarkdownBlock) -> tuple[list[str], list[Qt.AlignmentFlag], list[list[str]]]:
    """GFM 표 블록에서 (헤더 셀, 열별 정렬 플래그, 데이터 행 2차원 배열)을 추출한다."""
    body = _block_body_without_trailing(block)
    lines = body.splitlines()
    if len(lines) < 2:
        return [], [], []

    def _extract_row(line: str) -> list[str]:
        spans = _locate_table_cell_spans(line)
        return [line[s:e].strip().replace("\\|", "|") for s, e in spans]

    headers = _extract_row(lines[0])
    delim_raw = _extract_row(lines[1])
    alignments: list[Qt.AlignmentFlag] = []
    for col_idx in range(len(headers)):
        token = delim_raw[col_idx] if col_idx < len(delim_raw) else "---"
        if token.startswith(":") and token.endswith(":"):
            alignments.append(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        elif token.endswith(":"):
            alignments.append(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        else:
            alignments.append(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    data_rows: list[list[str]] = []
    for row_line in lines[2:]:
        cells = _extract_row(row_line)
        if len(cells) < len(headers):
            cells.extend([""] * (len(headers) - len(cells)))
        data_rows.append(cells[: len(headers)])

    return headers, alignments, data_rows


def _parse_mermaid_preview(code: str) -> dict[str, Any]:
    """순수 Python으로 Mermaid 다이어그램 구조(종류, 참여자/노드, 메시지/엣지)를 추출한다."""
    raw_lines = [ln.strip() for ln in code.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
    if not raw_lines:
        return {"diagram_type": "mermaid", "kind": "empty", "nodes": [], "edges": []}

    header = raw_lines[0]
    header_low = header.lower()

    if header_low.startswith("sequencediagram"):
        participants: list[tuple[str, str]] = []
        seen_ids: dict[str, str] = {}
        messages: list[tuple[str, str, str, bool]] = []

        def _ensure_actor(actor_id: str, alias: str | None = None) -> None:
            clean_alias = (alias or actor_id).strip().strip('"')
            if actor_id not in seen_ids:
                seen_ids[actor_id] = clean_alias
                participants.append((actor_id, clean_alias))
            elif alias:
                seen_ids[actor_id] = clean_alias
                for idx, (pid, _) in enumerate(participants):
                    if pid == actor_id:
                        participants[idx] = (pid, clean_alias)
                        break

        for ln in raw_lines[1:]:
            pm = _SEQ_PARTICIPANT_RE.match(ln)
            if pm:
                _ensure_actor(pm.group(1), pm.group(2))
                continue
            mm = _SEQ_MESSAGE_RE.match(ln)
            if mm:
                src, arrow, dst, msg = mm.group(1), mm.group(2), mm.group(3), mm.group(4).strip()
                _ensure_actor(src)
                _ensure_actor(dst)
                dashed = arrow.startswith("--")
                messages.append((src, dst, msg, dashed))

        return {
            "diagram_type": "sequenceDiagram",
            "kind": "sequence",
            "participants": participants,
            "messages": messages,
        }

    # flowchart / graph / stateDiagram / erDiagram 공통 그래프 추출
    header_parts = header.split()
    diag_badge = header if len(header) <= 22 else header_parts[0]
    direction = "LR" if any(tok.upper() in ("LR", "RL") for tok in header_parts[1:2]) else "TD"

    nodes: dict[str, dict[str, str]] = {}
    node_order: list[str] = []
    edges: list[tuple[str, str, str, bool]] = []

    def _register_node_token(raw_tok: str) -> str:
        cleaned = raw_tok.strip().rstrip(";")
        if cleaned.lower().startswith("subgraph "):
            return ""
        m = _FLOW_NODE_TOKEN_RE.match(cleaned)
        if not m:
            nid = re.sub(r"\W+", "_", cleaned)[:18] or "node"
            label = cleaned[:28]
            shape = "rect"
        else:
            nid = m.group(1)
            groups = m.groups()[1:]
            picked = next((g for g in groups if g is not None), None)
            label = (picked if picked is not None else nid).strip()
            shape = "diamond" if (m.group(6) is not None or m.group(7) is not None) else "rect"

        if nid not in nodes:
            nodes[nid] = {"id": nid, "label": label or nid, "shape": shape}
            node_order.append(nid)
        elif label and label != nid:
            nodes[nid]["label"] = label
            nodes[nid]["shape"] = shape
        return nid

    for ln in raw_lines[1:]:
        low = ln.lower()
        if low == "end" or low.startswith(("subgraph ", "classdef ", "class ", "style ", "click ")):
            continue
        em = _FLOW_EDGE_RE.match(ln)
        if em:
            left_part, arrow, edge_lbl, right_part = em.group(1), em.group(2), em.group(4) or "", em.group(5)
            left_tokens = [t.strip() for t in left_part.split("&") if t.strip()]
            right_tokens = [t.strip() for t in right_part.split("&") if t.strip()]
            dashed = "." in arrow
            for lt in left_tokens:
                src_id = _register_node_token(lt)
                for rt in right_tokens:
                    dst_id = _register_node_token(rt)
                    if src_id and dst_id:
                        edges.append((src_id, dst_id, edge_lbl.strip(), dashed))
        else:
            if ":" in ln and header_low.startswith("statediagram"):
                parts = ln.split(":", 1)
                nid = _register_node_token(parts[0])
                if nid:
                    nodes[nid]["label"] = f"{nid}: {parts[1].strip()}"
            elif not ln.startswith(("{", "}")):
                _register_node_token(ln)

    ordered_nodes = [nodes[nid] for nid in node_order]
    return {
        "diagram_type": diag_badge,
        "kind": "graph",
        "direction": direction,
        "nodes": ordered_nodes,
        "edges": edges,
        "raw_lines": raw_lines[1:],
    }


class AutoHeightPlainTextEdit(QPlainTextEdit):
    """문단·목록·코드 인라인 편집용 자동 높이 텍스트 에디터 (Ctrl+Enter 확정, Esc 취소)."""

    commit_requested = pyqtSignal()
    cancel_requested = pyqtSignal()

    def __init__(self, monospace: bool = False, min_lines: int = 2, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._min_lines = max(1, min_lines)
        self._emitting = False

        font = QFont(_MD_FONT_FAMILIES_MONO[0] if monospace else _MD_FONT_FAMILIES_SANS[0])
        font.setFamilies(list(_MD_FONT_FAMILIES_MONO if monospace else _MD_FONT_FAMILIES_SANS))
        font.setPixelSize(13 if monospace else 14)
        self.setFont(font)

        self.setTabChangesFocus(False)
        self.textChanged.connect(self._adjust_height)
        self._adjust_height()

    def _adjust_height(self) -> None:
        fm = QFontMetrics(self.font())
        line_cnt = max(self._min_lines, self.document().blockCount())
        target_h = min(420, max(52, line_cnt * (fm.lineSpacing() + 3) + 22))
        if self.height() != target_h:
            self.setFixedHeight(target_h)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self._safe_commit()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_requested.emit()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self._safe_commit()

    def _safe_commit(self) -> None:
        if self._emitting:
            return
        self._emitting = True
        try:
            self.commit_requested.emit()
        finally:
            self._emitting = False


class AdaptiveStackedWidget(QWidget):
    """QStackedLayout의 heightForWidth 무시 버그를 피하기 위해 QVBoxLayout show/hide로 동작하는 스택 위젯."""

    currentChanged = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._pages: list[QWidget] = []
        self._current_index: int = -1
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def addWidget(self, widget: QWidget) -> int:
        idx = len(self._pages)
        self._pages.append(widget)
        self._layout.addWidget(widget)
        if idx == 0:
            self._current_index = 0
            widget.show()
        else:
            widget.hide()
        self.updateGeometry()
        return idx

    def count(self) -> int:
        return len(self._pages)

    def widget(self, index: int) -> QWidget | None:
        if 0 <= index < len(self._pages):
            return self._pages[index]
        return None

    def currentIndex(self) -> int:
        return self._current_index

    def currentWidget(self) -> QWidget | None:
        return self.widget(self._current_index)

    def setCurrentIndex(self, index: int) -> None:
        if not (0 <= index < len(self._pages)):
            return
        changed = index != self._current_index
        self._current_index = index
        for i, w in enumerate(self._pages):
            w.setVisible(i == index)
        self.updateGeometry()
        if changed:
            self.currentChanged.emit(index)

    def setCurrentWidget(self, widget: QWidget) -> None:
        for i, w in enumerate(self._pages):
            if w is widget:
                self.setCurrentIndex(i)
                return


class ClickableRichLabel(QLabel):
    """클릭 시 인라인 편집 전환 시그널을 내보내는 마크다운 렌더링 라벨."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        font = QFont(_MD_FONT_FAMILIES_SANS[0])
        font.setFamilies(list(_MD_FONT_FAMILIES_SANS))
        font.setPixelSize(14)
        self.setFont(font)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setContentsMargins(0, 0, 0, 0)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class MermaidDiagramCanvas(QWidget):
    """외부 웹엔진 없이 시퀀스 다이어그램·플로우차트를 벡터로 그리는 순수 PyQt6 캔버스."""

    clicked = pyqtSignal()

    def __init__(self, code: str, dark: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dark = dark
        self._parsed: dict[str, Any] = {}
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.set_diagram_code(code)

    def set_theme(self, dark: bool) -> None:
        self._dark = dark
        self.update()

    def set_diagram_code(self, code: str) -> str:
        self._parsed = _parse_mermaid_preview(code)
        kind = self._parsed.get("kind")
        if kind == "sequence":
            msg_cnt = len(self._parsed.get("messages", []))
            actor_cnt = len(self._parsed.get("participants", []))
            height = max(130, 88 + msg_cnt * 38 + (28 if actor_cnt > 0 else 0))
        elif kind == "graph":
            nodes = self._parsed.get("nodes", [])
            direction = self._parsed.get("direction", "TD")
            if direction == "LR":
                rows = max(1, (len(nodes) + 3) // 4)
                height = max(120, 44 + rows * 72)
            else:
                rows = max(1, (len(nodes) + 1) // 2)
                height = max(130, 40 + rows * 66)
        else:
            height = 84
        self.setFixedHeight(min(540, height))
        self.update()
        return str(self._parsed.get("diagram_type") or "mermaid")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def _draw_arrowhead(self, painter: QPainter, tip: QPointF, from_pt: QPointF, color: QColor) -> None:
        dx = tip.x() - from_pt.x()
        dy = tip.y() - from_pt.y()
        length = max(1.0, (dx * dx + dy * dy) ** 0.5)
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        size = 7.0
        p1 = QPointF(tip.x() - ux * size + px * (size * 0.52), tip.y() - uy * size + py * (size * 0.52))
        p2 = QPointF(tip.x() - ux * size - px * (size * 0.52), tip.y() - uy * size - py * (size * 0.52))
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPolygon(QPolygonF([tip, p1, p2]))
        painter.restore()

    def _paint_sequence(self, painter: QPainter, pal: dict[str, str]) -> None:
        actors: list[tuple[str, str]] = self._parsed.get("participants", [])
        messages: list[tuple[str, str, str, bool]] = self._parsed.get("messages", [])
        if not actors:
            painter.setPen(QColor(pal["text_muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "시퀀스 참여자가 아직 정의되지 않았습니다 (클릭해 편집)")
            return

        w = max(320.0, float(self.width()))
        n = len(actors)
        margin_x = 64.0
        usable_w = max(120.0, w - margin_x * 2.0)
        step_x = usable_w / max(1, n - 1) if n > 1 else 0.0

        actor_x: dict[str, float] = {}
        for idx, (aid, _) in enumerate(actors):
            actor_x[aid] = (w / 2.0) if n == 1 else (margin_x + idx * step_x)

        box_w = min(132.0, max(80.0, (step_x - 16.0) if n > 1 else 124.0))
        box_h = 30.0
        top_y = 12.0
        bottom_y = float(self.height()) - 38.0

        # Lifelines
        dash_pen = QPen(QColor(pal["border_subtle"]), 1.3, Qt.PenStyle.DashLine)
        painter.setPen(dash_pen)
        for aid, _ in actors:
            cx = actor_x[aid]
            painter.drawLine(QPointF(cx, top_y + box_h), QPointF(cx, max(top_y + box_h + 16.0, bottom_y)))

        # Actor boxes (top & bottom)
        box_bg = QColor(pal["bg_elevated"])
        box_border = QPen(QColor(pal["accent_primary"]), 1.4)
        text_col = QColor(pal["text_primary"])
        fm = QFontMetrics(painter.font())

        for y_pos in (top_y, bottom_y):
            for aid, alias in actors:
                cx = actor_x[aid]
                rect = QRectF(cx - box_w / 2.0, y_pos, box_w, box_h)
                painter.setPen(box_border)
                painter.setBrush(box_bg)
                painter.drawRoundedRect(rect, 6.0, 6.0)
                painter.setPen(text_col)
                elided = fm.elidedText(alias, Qt.TextElideMode.ElideRight, int(box_w - 12))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, elided)

        # Messages
        y_cursor = top_y + box_h + 26.0
        accent_col = QColor(pal["accent_primary"])
        sec_col = QColor(pal["text_secondary"])

        for src, dst, label, dashed in messages:
            x1 = actor_x.get(src, margin_x)
            x2 = actor_x.get(dst, margin_x)
            line_pen = QPen(
                accent_col,
                1.5,
                Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine,
            )
            painter.setPen(line_pen)
            if abs(x2 - x1) < 2.0:
                loop_rect = QRectF(x1, y_cursor - 6.0, 34.0, 14.0)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(loop_rect, 4.0, 4.0)
            else:
                painter.drawLine(QPointF(x1, y_cursor), QPointF(x2, y_cursor))
                self._draw_arrowhead(painter, QPointF(x2, y_cursor), QPointF(x1, y_cursor), accent_col)

            if label:
                mid_x = (x1 + x2) / 2.0
                lbl_w = min(220.0, float(fm.horizontalAdvance(label) + 14))
                pill = QRectF(mid_x - lbl_w / 2.0, y_cursor - 18.0, lbl_w, 16.0)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(pal["bg_surface"]))
                painter.drawRoundedRect(pill, 4.0, 4.0)
                painter.setPen(sec_col)
                elided_msg = fm.elidedText(label, Qt.TextElideMode.ElideRight, int(lbl_w - 8))
                painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, elided_msg)

            y_cursor += 36.0

    def _paint_graph(self, painter: QPainter, pal: dict[str, str]) -> None:
        nodes: list[dict[str, str]] = self._parsed.get("nodes", [])
        edges: list[tuple[str, str, str, bool]] = self._parsed.get("edges", [])
        direction = self._parsed.get("direction", "TD")

        if not nodes:
            raw_lines = self._parsed.get("raw_lines", [])
            preview = " · ".join(raw_lines[:3]) if raw_lines else "빈 다이어그램 (클릭해 편집)"
            painter.setPen(QColor(pal["text_secondary"]))
            painter.drawText(self.rect().adjusted(12, 8, -12, -8), Qt.AlignmentFlag.AlignCenter, preview)
            return

        w = max(320.0, float(self.width()))
        h = max(110.0, float(self.height()))
        cols = min(4, max(1, len(nodes))) if direction == "LR" else min(2, max(1, len(nodes)))
        rows = max(1, (len(nodes) + cols - 1) // cols)

        cell_w = (w - 32.0) / cols
        cell_h = (h - 20.0) / rows
        node_w = min(152.0, max(82.0, cell_w - 44.0))
        node_h = 36.0

        centers: dict[str, QPointF] = {}
        rects: dict[str, QRectF] = {}
        for idx, nd in enumerate(nodes):
            r = idx // cols
            c = idx % cols
            cx = 16.0 + c * cell_w + cell_w / 2.0
            cy = 10.0 + r * cell_h + cell_h / 2.0
            centers[nd["id"]] = QPointF(cx, cy)
            rects[nd["id"]] = QRectF(cx - node_w / 2.0, cy - node_h / 2.0, node_w, node_h)

        accent_col = QColor(pal["accent_primary"])
        fm = QFontMetrics(painter.font())

        # Edges first
        edge_label_items: list[tuple[QPointF, str]] = []
        for src_id, dst_id, edge_lbl, dashed in edges:
            p1 = centers.get(src_id)
            p2 = centers.get(dst_id)
            if p1 is None or p2 is None or src_id == dst_id:
                continue
            pen = QPen(
                accent_col,
                1.5,
                Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine,
            )
            painter.setPen(pen)
            dx = p2.x() - p1.x()
            dy = p2.y() - p1.y()
            dist = max(1.0, (dx * dx + dy * dy) ** 0.5)
            ux, uy = dx / dist, dy / dist
            src_half = (node_w / 2.0 + 4.0) if abs(ux) >= abs(uy) else (node_h / 2.0 + 4.0)
            dst_half = (node_w / 2.0 + 6.0) if abs(ux) >= abs(uy) else (node_h / 2.0 + 6.0)
            start_pt = QPointF(p1.x() + ux * min(src_half, dist * 0.4), p1.y() + uy * min(src_half, dist * 0.4))
            stop = QPointF(p2.x() - ux * min(dst_half, dist * 0.4), p2.y() - uy * min(dst_half, dist * 0.4))
            painter.drawLine(start_pt, stop)
            self._draw_arrowhead(painter, stop, start_pt, accent_col)

            if edge_lbl:
                edge_label_items.append((QPointF((start_pt.x() + stop.x()) / 2.0, (start_pt.y() + stop.y()) / 2.0), edge_lbl))

        # Nodes on top
        for nd in nodes:
            nid = nd["id"]
            rect = rects[nid]
            painter.setPen(QPen(accent_col, 1.45))
            painter.setBrush(QColor(pal["bg_elevated"]))
            if nd.get("shape") == "diamond":
                path = QPainterPath()
                cx, cy = rect.center().x(), rect.center().y()
                path.moveTo(cx, rect.top() - 4.0)
                path.lineTo(rect.right() + 4.0, cy)
                path.lineTo(cx, rect.bottom() + 4.0)
                path.lineTo(rect.left() - 4.0, cy)
                path.closeSubpath()
                painter.drawPath(path)
            else:
                painter.drawRoundedRect(rect, 7.0, 7.0)

            painter.setPen(QColor(pal["text_primary"]))
            elided = fm.elidedText(nd["label"], Qt.TextElideMode.ElideRight, int(rect.width() - 14))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, elided)

        # Edge label pills drawn last so text is never obscured
        for mid_pt, edge_lbl in edge_label_items:
            lw = min(130.0, float(fm.horizontalAdvance(edge_lbl) + 12))
            lrect = QRectF(mid_pt.x() - lw / 2.0, mid_pt.y() - 9.0, lw, 18.0)
            painter.setPen(QPen(QColor(pal["border_subtle"]), 1.0))
            painter.setBrush(QColor(pal["bg_surface"]))
            painter.drawRoundedRect(lrect, 4.0, 4.0)
            painter.setPen(QColor(pal["text_secondary"]))
            painter.drawText(
                lrect,
                Qt.AlignmentFlag.AlignCenter,
                fm.elidedText(edge_lbl, Qt.TextElideMode.ElideRight, int(lw - 6)),
            )

    def paintEvent(self, _event: QPaintEvent) -> None:
        pal = _palette_for(self._dark)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        font = QFont(_MD_FONT_FAMILIES_SANS[0])
        font.setFamilies(list(_MD_FONT_FAMILIES_SANS))
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)

        kind = self._parsed.get("kind")
        if kind == "sequence":
            self._paint_sequence(painter, pal)
        elif kind == "graph":
            self._paint_graph(painter, pal)
        else:
            painter.setPen(QColor(pal["text_muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Mermaid 다이어그램 (클릭해 코드 편집)")
        painter.end()


class BaseBlockCard(QFrame):
    """모든 라이브 마크다운 블록 카드의 공통 베이스."""

    def __init__(self, block_id: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.block_id = block_id
        self._find_highlighted = False
        self.setProperty("mdBlockCard", True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def set_find_highlight(self, highlighted: bool, palette: dict[str, str]) -> None:
        self._find_highlighted = highlighted
        if highlighted:
            self.setStyleSheet(
                f"QFrame[mdBlockCard='true'] {{ background-color: {palette['bg_surface']}; "
                f"border: 1.5px solid {palette['accent_primary']}; border-radius: 8px; }}"
            )
        else:
            self.setStyleSheet("")

    def refresh_theme(self, dark: bool) -> None:
        pass


class HeadingBlockCard(BaseBlockCard):
    """ATX 헤딩(H1~H6) 클릭 즉시 QLineEdit 인라인 편집 카드."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_commit_raw: Callable[[str, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_commit_raw = on_commit_raw
        self._level = int(block.meta.get("level") or 1)
        self._committing = False

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(4, 10, 4, 4)
        vbox.setSpacing(4)

        self.stack = AdaptiveStackedWidget(self)
        self.view_label = ClickableRichLabel(self.stack)
        self.edit_input = QLineEdit(self.stack)

        px = _HEADING_PIXEL_SIZES.get(self._level, 15)
        h_font = QFont(_MD_FONT_FAMILIES_SANS[0])
        h_font.setFamilies(list(_MD_FONT_FAMILIES_SANS))
        h_font.setPixelSize(px)
        h_font.setWeight(QFont.Weight.DemiBold)
        self.view_label.setFont(h_font)
        self.edit_input.setFont(h_font)

        self.view_label.clicked.connect(self.start_editing)
        self.edit_input.returnPressed.connect(self.commit_editing)
        self.edit_input.editingFinished.connect(self.commit_editing)
        self.edit_input.installEventFilter(self)

        self.stack.addWidget(self.view_label)
        self.stack.addWidget(self.edit_input)
        vbox.addWidget(self.stack)

        self.divider = QFrame(self)
        self.divider.setFixedHeight(1)
        self.divider.setVisible(self._level in (1, 2))
        vbox.addWidget(self.divider)

        self._render_label()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.edit_input and event.type() == QEvent.Type.KeyPress:
            assert isinstance(event, QKeyEvent)
            if event.key() == Qt.Key.Key_Escape:
                self._committing = True
                self.stack.setCurrentWidget(self.view_label)
                self._committing = False
                return True
        return super().eventFilter(watched, event)

    def _render_label(self) -> None:
        pal = _palette_for(self._dark)
        raw_body = _block_body_without_trailing(self._block)
        stripped_title = re.sub(r"^[ \t]{0,3}#{1,6}[ \t]*", "", raw_body)
        self.view_label.setStyleSheet(f"color: {pal['text_primary']};")
        self.edit_input.setStyleSheet(
            f"color: {pal['text_primary']}; background-color: {pal['bg_elevated']}; "
            f"border: 1px solid {pal['accent_primary']}; border-radius: 6px; padding: 2px 6px;"
        )
        self.view_label.setText(_render_inline_markdown_html(stripped_title or raw_body, pal))
        self.divider.setStyleSheet(f"background-color: {pal['border_subtle']}; border: none;")

    def start_editing(self) -> None:
        raw_body = _block_body_without_trailing(self._block)
        self.edit_input.setText(raw_body)
        self.stack.setCurrentWidget(self.edit_input)
        self.edit_input.setFocus(Qt.FocusReason.MouseFocusReason)
        self.edit_input.end(False)

    def commit_editing(self) -> None:
        if self._committing or self.stack.currentWidget() is not self.edit_input:
            return
        self._committing = True
        try:
            new_line = self.edit_input.text()
            old_body = _block_body_without_trailing(self._block)
            self.stack.setCurrentWidget(self.view_label)
            if new_line.strip() and new_line != old_body:
                self._on_commit_raw(self.block_id, new_line)
                self._render_label()
        finally:
            self._committing = False

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self._render_label()


class TextBlockCard(BaseBlockCard):
    """문단(PARAGRAPH) 및 인용(BLOCKQUOTE) 클릭 즉시 자동 높이 인라인 편집 카드."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_commit_raw: Callable[[str, str], None],
        is_quote: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_commit_raw = on_commit_raw
        self._is_quote = is_quote

        hbox = QHBoxLayout(self)
        hbox.setContentsMargins(4, 3, 4, 3)
        hbox.setSpacing(10)

        self.quote_bar = QFrame(self)
        self.quote_bar.setFixedWidth(3)
        self.quote_bar.setVisible(is_quote)
        hbox.addWidget(self.quote_bar)

        self.stack = AdaptiveStackedWidget(self)
        self.view_label = ClickableRichLabel(self.stack)
        self.editor = AutoHeightPlainTextEdit(monospace=False, min_lines=2, parent=self.stack)

        self.view_label.clicked.connect(self.start_editing)
        self.editor.commit_requested.connect(self.commit_editing)
        self.editor.cancel_requested.connect(self.cancel_editing)

        self.stack.addWidget(self.view_label)
        self.stack.addWidget(self.editor)
        hbox.addWidget(self.stack, 1)

        self._render_view()

    def _render_view(self) -> None:
        pal = _palette_for(self._dark)
        raw_body = _block_body_without_trailing(self._block)
        if self._is_quote:
            lines = [re.sub(r"^[ \t]{0,3}>[ \t]?", "", ln) for ln in raw_body.splitlines()]
            display_txt = "\n".join(lines)
            self.quote_bar.setStyleSheet(f"background-color: {pal['accent_primary']}; border-radius: 1px;")
            self.view_label.setStyleSheet(f"color: {pal['text_secondary']};")
        else:
            display_txt = raw_body
            self.view_label.setStyleSheet(f"color: {pal['text_primary']};")

        self.view_label.setText(_render_inline_markdown_html(display_txt, pal))

    def start_editing(self) -> None:
        self.editor.setPlainText(_block_body_without_trailing(self._block))
        self.stack.setCurrentWidget(self.editor)
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def commit_editing(self) -> None:
        if self.stack.currentWidget() is not self.editor:
            return
        new_txt = self.editor.toPlainText()
        old_txt = _block_body_without_trailing(self._block)
        self.stack.setCurrentWidget(self.view_label)
        if new_txt != old_txt:
            self._on_commit_raw(self.block_id, new_txt)
            self._render_view()

    def cancel_editing(self) -> None:
        self.stack.setCurrentWidget(self.view_label)

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self._render_view()


class FrontmatterBlockCard(BaseBlockCard):
    """YAML 프론트매터 접이식 고정폭 메타 카드 + 인라인 편집."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_commit_raw: Callable[[str, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_commit_raw = on_commit_raw
        self._expanded = True

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(12, 10, 12, 10)
        vbox.setSpacing(6)

        hdr = QHBoxLayout()
        self.toggle_btn = QPushButton("YAML 메타데이터 (접기)", self)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._toggle_expand)
        hdr.addWidget(self.toggle_btn)
        hdr.addStretch(1)

        self.edit_btn = QPushButton("편집", self)
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.start_editing)
        hdr.addWidget(self.edit_btn)
        vbox.addLayout(hdr)

        self.stack = AdaptiveStackedWidget(self)
        self.meta_label = ClickableRichLabel(self.stack)
        mono = QFont(_MD_FONT_FAMILIES_MONO[0])
        mono.setFamilies(list(_MD_FONT_FAMILIES_MONO))
        mono.setPixelSize(12)
        self.meta_label.setFont(mono)
        self.meta_label.clicked.connect(self.start_editing)

        self.editor = AutoHeightPlainTextEdit(monospace=True, min_lines=4, parent=self.stack)
        self.editor.commit_requested.connect(self.commit_editing)
        self.editor.cancel_requested.connect(lambda: self.stack.setCurrentWidget(self.meta_label))

        self.stack.addWidget(self.meta_label)
        self.stack.addWidget(self.editor)
        vbox.addWidget(self.stack)

        self._render_view()

    def _toggle_expand(self) -> None:
        self._expanded = not self._expanded
        self.stack.setVisible(self._expanded)
        self.toggle_btn.setText("YAML 메타데이터 (접기)" if self._expanded else "YAML 메타데이터 (펼치기)")

    def _render_view(self) -> None:
        pal = _palette_for(self._dark)
        raw_body = _block_body_without_trailing(self._block)
        lines = raw_body.splitlines()
        inner = "\n".join(lines[1:-1]) if len(lines) >= 2 else raw_body
        self.meta_label.setText(html.escape(inner).replace("\n", "<br/>"))
        self.meta_label.setStyleSheet(f"color: {pal['text_secondary']};")

    def start_editing(self) -> None:
        if not self._expanded:
            self._toggle_expand()
        self.editor.setPlainText(_block_body_without_trailing(self._block))
        self.stack.setCurrentWidget(self.editor)
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def commit_editing(self) -> None:
        if self.stack.currentWidget() is not self.editor:
            return
        new_txt = self.editor.toPlainText()
        old_txt = _block_body_without_trailing(self._block)
        self.stack.setCurrentWidget(self.meta_label)
        if new_txt != old_txt:
            self._on_commit_raw(self.block_id, new_txt)
            self._render_view()

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self._render_view()


class _TaskCheckBox(QCheckBox):
    """QSS 환경에서도 고대비 벡터 체크마크(✓)가 선명하게 그려지는 체크박스."""

    def __init__(self, accent_hex: str, border_hex: str, bg_hex: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accent = QColor(accent_hex)
        self._border = QColor(border_hex)
        self._bg = QColor(bg_hex)
        self.setFixedSize(18, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(1.5, 1.5, 15.0, 15.0)
        if self.isChecked():
            painter.setPen(QPen(self._accent, 1.2))
            painter.setBrush(self._accent)
            painter.drawRoundedRect(rect, 3.8, 3.8)
            tick = QPainterPath()
            tick.moveTo(5.0, 9.2)
            tick.lineTo(7.8, 12.1)
            tick.lineTo(13.1, 6.2)
            pen = QPen(QColor("#FFFFFF"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(tick)
        else:
            painter.setPen(QPen(self._border, 1.4))
            painter.setBrush(self._bg)
            painter.drawRoundedRect(rect, 3.8, 3.8)
        painter.end()


class ListBlockCard(BaseBlockCard):
    """체크박스 1클릭 무손실 토글(toggle_task_checkbox) + 전체 목록 인라인 편집 카드."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_toggle_checkbox: Callable[[str, int], None],
        on_commit_raw: Callable[[str, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_toggle_checkbox = on_toggle_checkbox
        self._on_commit_raw = on_commit_raw
        self.checkboxes: dict[int, QCheckBox] = {}

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(4, 3, 4, 3)
        vbox.setSpacing(4)

        self.stack = AdaptiveStackedWidget(self)
        self.items_container = QWidget(self.stack)
        self.items_layout = QVBoxLayout(self.items_container)
        self.items_layout.setContentsMargins(0, 0, 0, 0)
        self.items_layout.setSpacing(5)

        self.editor = AutoHeightPlainTextEdit(monospace=False, min_lines=3, parent=self.stack)
        self.editor.commit_requested.connect(self.commit_editing)
        self.editor.cancel_requested.connect(lambda: self.stack.setCurrentWidget(self.items_container))

        self.stack.addWidget(self.items_container)
        self.stack.addWidget(self.editor)
        vbox.addWidget(self.stack)

        self._rebuild_items()

    def _clear_items(self) -> None:
        self.checkboxes.clear()
        while self.items_layout.count():
            item = self.items_layout.takeAt(0)
            if item is None:
                continue
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _rebuild_items(self) -> None:
        self._clear_items()
        pal = _palette_for(self._dark)
        lines = _block_body_without_trailing(self._block).splitlines()

        body_font = QFont(_MD_FONT_FAMILIES_SANS[0])
        body_font.setFamilies(list(_MD_FONT_FAMILIES_SANS))
        body_font.setPixelSize(14)

        marker_font = QFont(_MD_FONT_FAMILIES_SANS[0])
        marker_font.setFamilies(list(_MD_FONT_FAMILIES_SANS))
        marker_font.setPixelSize(14)
        marker_font.setWeight(QFont.Weight.DemiBold)

        for line_idx, raw_line in enumerate(lines):
            row_w = QWidget(self.items_container)
            row_h = QHBoxLayout(row_w)
            indent_spaces = len(raw_line) - len(raw_line.lstrip(" \t"))
            row_h.setContentsMargins(min(72, indent_spaces * 10), 2, 4, 2)
            row_h.setSpacing(8)

            cb_match = _TASK_CHECKBOX_RE.match(raw_line)
            if cb_match:
                is_checked = cb_match.group(2) in ("x", "X")
                remainder = raw_line[cb_match.end() :].lstrip(" \t")
                cb = _TaskCheckBox(
                    pal["accent_primary"],
                    pal["text_muted"],
                    pal["bg_surface"],
                    row_w,
                )
                with QSignalBlocker(cb):
                    cb.setChecked(is_checked)
                cb.toggled.connect(lambda _state, idx=line_idx: self._handle_cb_toggled(idx))
                row_h.addWidget(cb, 0, Qt.AlignmentFlag.AlignTop)
                self.checkboxes[line_idx] = cb

                lbl = ClickableRichLabel(row_w)
                lbl.setFont(body_font)
                lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                lbl.setContentsMargins(0, 0, 0, 0)
                rendered_html = _render_inline_markdown_html(remainder, pal)
                if is_checked:
                    lbl.setText(f"<s>{rendered_html}</s>")
                    lbl.setStyleSheet(f"color: {pal['text_muted']};")
                else:
                    lbl.setText(rendered_html)
                    lbl.setStyleSheet(f"color: {pal['text_primary']};")
                lbl.clicked.connect(self.start_editing)
                row_h.addWidget(lbl, 1, Qt.AlignmentFlag.AlignTop)
            else:
                stripped = raw_line.lstrip(" \t")
                bullet_m = re.match(r"^([-*+]|\d+[.)])[ \t]+(.*)$", stripped)
                marker = bullet_m.group(1) if bullet_m else "•"
                body_txt = bullet_m.group(2) if bullet_m else stripped

                m_lbl = QLabel("•" if marker in ("-", "*", "+") else marker, row_w)
                m_lbl.setFont(marker_font)
                m_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
                m_lbl.setMinimumWidth(24)
                m_lbl.setContentsMargins(0, 0, 0, 0)
                m_lbl.setStyleSheet(f"color: {pal['accent_primary']}; font-weight: 600;")
                row_h.addWidget(m_lbl, 0, Qt.AlignmentFlag.AlignTop)

                lbl = ClickableRichLabel(row_w)
                lbl.setFont(body_font)
                lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                lbl.setContentsMargins(0, 0, 0, 0)
                lbl.setText(_render_inline_markdown_html(body_txt, pal))
                lbl.setStyleSheet(f"color: {pal['text_primary']};")
                lbl.clicked.connect(self.start_editing)
                row_h.addWidget(lbl, 1, Qt.AlignmentFlag.AlignTop)

            self.items_layout.addWidget(row_w)

    def _handle_cb_toggled(self, line_idx: int) -> None:
        self._on_toggle_checkbox(self.block_id, line_idx)
        self._rebuild_items()

    def start_editing(self) -> None:
        self.editor.setPlainText(_block_body_without_trailing(self._block))
        self.stack.setCurrentWidget(self.editor)
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def commit_editing(self) -> None:
        if self.stack.currentWidget() is not self.editor:
            return
        new_txt = self.editor.toPlainText()
        old_txt = _block_body_without_trailing(self._block)
        self.stack.setCurrentWidget(self.items_container)
        if new_txt != old_txt:
            self._on_commit_raw(self.block_id, new_txt)
            self._rebuild_items()

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self._rebuild_items()


class TableBlockCard(BaseBlockCard):
    """GFM 표 셀 직접 편집 카드 (QSignalBlocker 재진입 방어 및 헤더 더블클릭 편집)."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_cell_commit: Callable[[str, int, int, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_cell_commit = on_cell_commit
        self._headers: list[str] = []
        self._cell_cache: dict[tuple[int, int], str] = {}

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(8, 8, 8, 8)
        vbox.setSpacing(4)

        self.table = QTableWidget(self)
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().sectionDoubleClicked.connect(self._on_header_double_clicked)
        self.table.cellChanged.connect(self._on_cell_changed)

        vbox.addWidget(self.table)
        self.populate_from_block()

    def populate_from_block(self) -> None:
        headers, alignments, data_rows = _parse_gfm_table_cells(self._block)
        self._headers = list(headers)
        self._cell_cache.clear()

        with QSignalBlocker(self.table):
            self.table.clear()
            self.table.setColumnCount(len(headers))
            self.table.setRowCount(len(data_rows))
            self.table.setHorizontalHeaderLabels(headers)

            for r_idx, row_vals in enumerate(data_rows):
                for c_idx, val in enumerate(row_vals):
                    self._cell_cache[(r_idx + 1, c_idx)] = val
                    item = QTableWidgetItem(val)
                    if c_idx < len(alignments):
                        item.setTextAlignment(alignments[c_idx])
                    self.table.setItem(r_idx, c_idx, item)

            self.table.resizeRowsToContents()
            header_h = max(36, self.table.horizontalHeader().sizeHint().height(), self.table.horizontalHeader().height())
            total_h = header_h + 10
            for r_idx in range(self.table.rowCount()):
                rh = max(38, self.table.rowHeight(r_idx) + 10)
                self.table.setRowHeight(r_idx, rh)
                total_h += rh
            self.table.setFixedHeight(min(460, max(92, total_h)))

        self._apply_table_style()

    def _apply_table_style(self) -> None:
        pal = _palette_for(self._dark)
        self.table.setStyleSheet(
            f"""
            QTableWidget {{
                background-color: {pal["bg_surface"]};
                color: {pal["text_primary"]};
                gridline-color: {pal["border_subtle"]};
                border: 1px solid {pal["border_subtle"]};
                border-radius: 8px;
            }}
            QHeaderView::section {{
                background-color: {pal["bg_elevated"]};
                color: {pal["text_primary"]};
                border: none;
                border-right: 1px solid {pal["border_subtle"]};
                border-bottom: 1px solid {pal["border_subtle"]};
                padding: 6px 10px;
                font-weight: 600;
            }}
            QTableWidget::item {{
                padding: 6px 10px;
            }}
            """
        )

    def _on_cell_changed(self, qt_row: int, qt_col: int) -> None:
        item = self.table.item(qt_row, qt_col)
        if item is None:
            return
        new_val = item.text()
        doc_row = qt_row + 1
        if self._cell_cache.get((doc_row, qt_col)) == new_val:
            return
        self._cell_cache[(doc_row, qt_col)] = new_val
        self._on_cell_commit(self.block_id, doc_row, qt_col, new_val)

    def edit_header_cell(self, col_index: int, new_value: str) -> None:
        if col_index < 0 or col_index >= len(self._headers):
            return
        if self._headers[col_index] == new_value:
            return
        self._headers[col_index] = new_value
        with QSignalBlocker(self.table):
            self.table.setHorizontalHeaderLabels(self._headers)
        self._on_cell_commit(self.block_id, 0, col_index, new_value)

    def _on_header_double_clicked(self, col_index: int) -> None:
        if col_index < 0 or col_index >= len(self._headers):
            return
        curr = self._headers[col_index]
        text, ok = QInputDialog.getText(self, "표 헤더 셀 편집", "헤더 이름:", text=curr)
        if ok and text != curr:
            self.edit_header_cell(col_index, text)

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self._apply_table_style()


class MermaidBlockCard(BaseBlockCard):
    """순수 PyQt6 벡터 다이어그램 미리보기 + 클릭 인라인 코드 편집 드로어 카드."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_commit_mermaid: Callable[[str, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_commit_mermaid = on_commit_mermaid

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(14, 12, 14, 12)
        vbox.setSpacing(8)

        # 상단 배지 + 코드 편집 버튼
        hdr = QHBoxLayout()
        hdr.setSpacing(8)

        self.type_badge = QLabel("mermaid", self)
        hdr.addWidget(self.type_badge)

        has_bundle = resolve_local_mermaid_js() is not None
        engine_txt = "로컬 번들 감지 · 벡터 프리뷰" if has_bundle else "네이티브 벡터 프리뷰"
        self.engine_badge = QLabel(engine_txt, self)
        hdr.addWidget(self.engine_badge)

        hdr.addStretch(1)

        self.edit_btn = QPushButton("코드 편집", self)
        self.edit_btn.setObjectName(f"MermaidEditBtn_{block.block_id}")
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.toggle_drawer)
        hdr.addWidget(self.edit_btn)
        vbox.addLayout(hdr)

        inner_code = str(block.meta.get("inner_body") or "")
        self.canvas = MermaidDiagramCanvas(inner_code, dark=dark, parent=self)
        self.canvas.clicked.connect(self.open_drawer)
        vbox.addWidget(self.canvas)

        # 하단 인라인 코드 드로어
        self.drawer = QFrame(self)
        self.drawer.setObjectName(f"MermaidDrawer_{block.block_id}")
        d_layout = QVBoxLayout(self.drawer)
        d_layout.setContentsMargins(0, 8, 0, 0)
        d_layout.setSpacing(6)

        self.code_editor = QPlainTextEdit(self.drawer)
        mono = QFont(_MD_FONT_FAMILIES_MONO[0])
        mono.setFamilies(list(_MD_FONT_FAMILIES_MONO))
        mono.setPixelSize(13)
        self.code_editor.setFont(mono)
        self.code_editor.setFixedHeight(136)
        self.code_editor.setPlainText(inner_code.rstrip("\r\n"))
        d_layout.addWidget(self.code_editor)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        self.apply_btn = QPushButton("적용", self.drawer)
        self.apply_btn.setObjectName(f"MermaidApplyBtn_{block.block_id}")
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self.apply_changes)
        btn_row.addWidget(self.apply_btn)

        self.close_btn = QPushButton("닫기", self.drawer)
        self.close_btn.setObjectName(f"MermaidCloseBtn_{block.block_id}")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close_drawer)
        btn_row.addWidget(self.close_btn)
        d_layout.addLayout(btn_row)

        self.drawer.setVisible(False)
        vbox.addWidget(self.drawer)

        diag_type = self.canvas.set_diagram_code(inner_code)
        self.type_badge.setText(diag_type)
        self._apply_card_style()

    def _apply_card_style(self) -> None:
        pal = _palette_for(self._dark)
        self.setStyleSheet(
            f"MermaidBlockCard {{ background-color: {pal['bg_surface']}; "
            f"border: 1px solid {pal['border_subtle']}; border-radius: 10px; }}"
        )
        self.type_badge.setStyleSheet(
            f"background-color: {pal['bg_elevated']}; color: {pal['accent_primary']}; "
            f"border-radius: 5px; padding: 2px 8px; font-size: 12px; font-weight: 600;"
        )
        self.engine_badge.setStyleSheet(f"color: {pal['text_muted']}; font-size: 11px;")

    def open_drawer(self) -> None:
        inner = str(self._block.meta.get("inner_body") or "").rstrip("\r\n")
        self.code_editor.setPlainText(inner)
        self.drawer.setVisible(True)
        self.code_editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def close_drawer(self) -> None:
        self.drawer.setVisible(False)

    def toggle_drawer(self) -> None:
        if self.drawer.isVisible():
            self.close_drawer()
        else:
            self.open_drawer()

    def apply_changes(self) -> None:
        new_code = self.code_editor.toPlainText()
        self._on_commit_mermaid(self.block_id, new_code)
        diag_type = self.canvas.set_diagram_code(new_code)
        self.type_badge.setText(diag_type)

    def set_find_highlight(self, highlighted: bool, palette: dict[str, str]) -> None:
        self._find_highlighted = highlighted
        if highlighted:
            self.setStyleSheet(
                f"MermaidBlockCard {{ background-color: {palette['bg_surface']}; "
                f"border: 2px solid {palette['accent_primary']}; border-radius: 10px; }}"
            )
        else:
            self._apply_card_style()

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self.canvas.set_theme(dark)
        self._apply_card_style()


class CodeBlockCard(BaseBlockCard):
    """언어 배지가 포함된 고정폭 코드 블록 카드 + 클릭 인라인 편집."""

    def __init__(
        self,
        block: MarkdownBlock,
        dark: bool,
        on_commit_raw: Callable[[str, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(block.block_id, parent)
        self._block = block
        self._dark = dark
        self._on_commit_raw = on_commit_raw

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(12, 10, 12, 10)
        vbox.setSpacing(6)

        hdr = QHBoxLayout()
        lang = str(block.meta.get("language") or "code")
        self.lang_badge = QLabel(lang, self)
        hdr.addWidget(self.lang_badge)
        hdr.addStretch(1)

        self.edit_btn = QPushButton("편집", self)
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.start_editing)
        hdr.addWidget(self.edit_btn)
        vbox.addLayout(hdr)

        self.stack = AdaptiveStackedWidget(self)
        self.code_label = ClickableRichLabel(self.stack)
        mono = QFont(_MD_FONT_FAMILIES_MONO[0])
        mono.setFamilies(list(_MD_FONT_FAMILIES_MONO))
        mono.setPixelSize(13)
        self.code_label.setFont(mono)
        self.code_label.clicked.connect(self.start_editing)

        self.editor = AutoHeightPlainTextEdit(monospace=True, min_lines=3, parent=self.stack)
        self.editor.commit_requested.connect(self.commit_editing)
        self.editor.cancel_requested.connect(lambda: self.stack.setCurrentWidget(self.code_label))

        self.stack.addWidget(self.code_label)
        self.stack.addWidget(self.editor)
        vbox.addWidget(self.stack)

        self._render_view()

    def _render_view(self) -> None:
        pal = _palette_for(self._dark)
        inner = str(self._block.meta.get("inner_body") or "").rstrip("\r\n")
        self.code_label.setText(f"<pre style='margin:0;'>{html.escape(inner)}</pre>")
        self.setStyleSheet(
            f"CodeBlockCard {{ background-color: {pal['code_bg']}; "
            f"border: 1px solid {pal['border_subtle']}; border-radius: 9px; }}"
        )
        self.lang_badge.setStyleSheet(
            f"background-color: {pal['bg_elevated']}; color: {pal['text_secondary']}; "
            f"border-radius: 5px; padding: 1px 7px; font-size: 11px; font-weight: 600;"
        )

    def start_editing(self) -> None:
        self.editor.setPlainText(_block_body_without_trailing(self._block))
        self.stack.setCurrentWidget(self.editor)
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)

    def commit_editing(self) -> None:
        if self.stack.currentWidget() is not self.editor:
            return
        new_txt = self.editor.toPlainText()
        old_txt = _block_body_without_trailing(self._block)
        self.stack.setCurrentWidget(self.code_label)
        if new_txt != old_txt:
            self._on_commit_raw(self.block_id, new_txt)
            # 갱신된 펜스 내부 본문 추출
            lines = new_txt.splitlines()
            inner = "\n".join(lines[1:-1]) if len(lines) >= 2 else new_txt
            self._block.meta["inner_body"] = inner + "\n"
            self._render_view()

    def set_find_highlight(self, highlighted: bool, palette: dict[str, str]) -> None:
        self._find_highlighted = highlighted
        if highlighted:
            self.setStyleSheet(
                f"CodeBlockCard {{ background-color: {palette['code_bg']}; "
                f"border: 2px solid {palette['accent_primary']}; border-radius: 9px; }}"
            )
        else:
            self._render_view()

    def refresh_theme(self, dark: bool) -> None:
        self._dark = dark
        self._render_view()


class MarkdownLiveEditorWidget(QWidget):
    """Typora/Obsidian 스타일 인라인 편집 마크다운 + Mermaid 뷰어 위젯 (순수 PyQt6)."""

    saved = pyqtSignal(str)
    dirty_changed = pyqtSignal(bool)
    content_changed = pyqtSignal(str)

    def __init__(self, dark: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.doc: LosslessMarkdownDocument | None = None
        self.mode: str = "live"
        self._dark: bool = bool(dark)
        self._last_dirty_emitted: bool = False
        self._syncing_editors: bool = False
        self._live_canvas_stale: bool = False
        self._external_edit_mode: bool = False

        self._block_cards: dict[str, BaseBlockCard] = {}
        self._find_query: str = ""
        self._find_matches: list[tuple[int, int, str]] = []
        self._find_index: int = -1

        self._raw_debounce = QTimer(self)
        self._raw_debounce.setSingleShot(True)
        self._raw_debounce.setInterval(500)
        self._raw_debounce.timeout.connect(self._flush_raw_editor_to_doc)

        self._build_ui()
        self._register_shortcuts()
        self.apply_theme(self._dark)
        self.load_text("", path=None, mark_clean=True)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. 상단 툴바
        self.toolbar = QFrame(self)
        self.toolbar.setObjectName("MdToolbar")
        self.toolbar.setFixedHeight(42)
        tb = QHBoxLayout(self.toolbar)
        tb.setContentsMargins(12, 6, 12, 6)
        tb.setSpacing(6)

        self.external_preview_badge = QLabel("실시간 미리 보기 · 우측 편집 반영", self.toolbar)
        self.external_preview_badge.setObjectName("MdExternalPreviewBadge")
        self.external_preview_badge.setVisible(False)
        tb.addWidget(self.external_preview_badge)

        self.btn_mode_live = QPushButton("바로 편집", self.toolbar)
        self.btn_mode_live.setObjectName("MdModeLiveBtn")
        self.btn_mode_live.setCheckable(True)
        self.btn_mode_live.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_live.clicked.connect(lambda: self.set_mode("live"))
        tb.addWidget(self.btn_mode_live)

        self.btn_mode_split = QPushButton("분할", self.toolbar)
        self.btn_mode_split.setObjectName("MdModeSplitBtn")
        self.btn_mode_split.setCheckable(True)
        self.btn_mode_split.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_split.clicked.connect(lambda: self.set_mode("split"))
        tb.addWidget(self.btn_mode_split)

        self.btn_mode_raw = QPushButton("원문 코드", self.toolbar)
        self.btn_mode_raw.setObjectName("MdModeRawBtn")
        self.btn_mode_raw.setCheckable(True)
        self.btn_mode_raw.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_raw.clicked.connect(lambda: self.set_mode("raw"))
        tb.addWidget(self.btn_mode_raw)

        tb.addStretch(1)

        self.btn_find_toggle = QPushButton("찾기 (Ctrl+F)", self.toolbar)
        self.btn_find_toggle.setObjectName("MdFindToggleBtn")
        self.btn_find_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_find_toggle.clicked.connect(self._toggle_find_bar)
        tb.addWidget(self.btn_find_toggle)

        self.dirty_badge = QLabel("저장됨", self.toolbar)
        self.dirty_badge.setObjectName("MdDirtyBadge")
        tb.addWidget(self.dirty_badge)

        self.btn_save = QPushButton("저장 (Ctrl+S)", self.toolbar)
        self.btn_save.setObjectName("MdSaveBtn")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.clicked.connect(lambda: self.save())
        tb.addWidget(self.btn_save)

        root.addWidget(self.toolbar)

        # 2. 인라인 찾기/바꾸기 바
        self.find_bar = QFrame(self)
        self.find_bar.setObjectName("MdFindBar")
        fb = QHBoxLayout(self.find_bar)
        fb.setContentsMargins(12, 6, 12, 6)
        fb.setSpacing(6)

        self.find_input = QLineEdit(self.find_bar)
        self.find_input.setObjectName("MdFindInput")
        self.find_input.setPlaceholderText("검색어 입력\u2026")
        self.find_input.returnPressed.connect(lambda: self.find_text(self.find_input.text(), forward=True))
        fb.addWidget(self.find_input, 1)

        self.replace_input = QLineEdit(self.find_bar)
        self.replace_input.setObjectName("MdReplaceInput")
        self.replace_input.setPlaceholderText("바꿀 내용\u2026")
        fb.addWidget(self.replace_input, 1)

        self.find_count_badge = QLabel("0 / 0", self.find_bar)
        self.find_count_badge.setObjectName("MdFindCountBadge")
        fb.addWidget(self.find_count_badge)

        self.btn_find_prev = QPushButton("이전", self.find_bar)
        self.btn_find_prev.setObjectName("MdFindPrevBtn")
        self.btn_find_prev.clicked.connect(lambda: self.find_text(self.find_input.text(), forward=False))
        fb.addWidget(self.btn_find_prev)

        self.btn_find_next = QPushButton("다음", self.find_bar)
        self.btn_find_next.setObjectName("MdFindNextBtn")
        self.btn_find_next.clicked.connect(lambda: self.find_text(self.find_input.text(), forward=True))
        fb.addWidget(self.btn_find_next)

        self.btn_replace_one = QPushButton("바꾸기", self.find_bar)
        self.btn_replace_one.setObjectName("MdReplaceOneBtn")
        self.btn_replace_one.clicked.connect(
            lambda: self.replace_current(self.find_input.text(), self.replace_input.text())
        )
        fb.addWidget(self.btn_replace_one)

        self.btn_replace_all = QPushButton("모두 바꾸기", self.find_bar)
        self.btn_replace_all.setObjectName("MdReplaceAllBtn")
        self.btn_replace_all.clicked.connect(
            lambda: self.replace_all(self.find_input.text(), self.replace_input.text())
        )
        fb.addWidget(self.btn_replace_all)

        self.btn_find_close = QPushButton("닫기", self.find_bar)
        self.btn_find_close.setObjectName("MdFindCloseBtn")
        self.btn_find_close.clicked.connect(lambda: self.find_bar.setVisible(False))
        fb.addWidget(self.btn_find_close)

        self.find_bar.setVisible(False)
        root.addWidget(self.find_bar)

        # 3. 본문 분할기 (좌: Live Scroll Canvas / 우: Raw Code Editor)
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setHandleWidth(8)

        self.live_scroll = QScrollArea(self.splitter)
        self.live_scroll.setWidgetResizable(True)
        self.live_scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.live_outer = QWidget(self.live_scroll)
        outer_hbox = QHBoxLayout(self.live_outer)
        outer_hbox.setSizeConstraint(QHBoxLayout.SizeConstraint.SetMinimumSize)
        outer_hbox.setContentsMargins(18, 16, 18, 24)
        outer_hbox.addStretch(1)

        self.live_column = QWidget(self.live_outer)
        self.live_column.setObjectName("MdDocumentSheet")
        self.live_column.setMaximumWidth(880)
        self.live_column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.live_layout = QVBoxLayout(self.live_column)
        self.live_layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        self.live_layout.setContentsMargins(28, 22, 28, 28)
        self.live_layout.setSpacing(6)
        outer_hbox.addWidget(self.live_column, 10)
        outer_hbox.addStretch(1)

        self.live_scroll.setWidget(self.live_outer)

        self.raw_editor = QPlainTextEdit(self.splitter)
        self.raw_editor.setObjectName("MdRawEditor")
        mono = QFont(_MD_FONT_FAMILIES_MONO[0])
        mono.setFamilies(list(_MD_FONT_FAMILIES_MONO))
        mono.setPixelSize(13)
        self.raw_editor.setFont(mono)
        self.raw_editor.textChanged.connect(self._on_raw_editor_text_changed)

        self.splitter.addWidget(self.live_scroll)
        self.splitter.addWidget(self.raw_editor)
        self.splitter.setSizes([640, 640])

        root.addWidget(self.splitter, 1)
        self.set_mode("live")

    def set_external_edit_mode(self, active: bool) -> None:
        """우측 본문 편집 창 연동 시 중복된 좌측 모드/저장 버튼을 숨기고 실시간 미리 보기 배지를 표시한다."""
        flag = bool(active)
        self._external_edit_mode = flag
        if flag and self.mode != "live":
            self.set_mode("live")
        for btn in (
            self.btn_mode_live,
            self.btn_mode_split,
            self.btn_mode_raw,
            self.dirty_badge,
            self.btn_save,
        ):
            btn.setVisible(not flag)
        self.external_preview_badge.setVisible(flag)

    def _register_shortcuts(self) -> None:
        self._shortcuts: list[QShortcut] = []
        for seq, handler in (
            ("Ctrl+S", lambda: self.save()),
            ("Ctrl+F", self._open_find_bar),
            ("Ctrl+H", self._open_replace_bar),
        ):
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(handler)
            self._shortcuts.append(sc)

    def _toggle_find_bar(self) -> None:
        if self.find_bar.isVisible():
            self.find_bar.setVisible(False)
        else:
            self._open_find_bar()

    def _open_find_bar(self) -> None:
        self.find_bar.setVisible(True)
        self.find_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.find_input.selectAll()

    def _open_replace_bar(self) -> None:
        self.find_bar.setVisible(True)
        self.replace_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.replace_input.selectAll()

    def load_file(self, path: Path | str) -> None:
        """디스크에서 마크다운 파일을 무손실 슬라이스 문서로 로드한다."""
        self._raw_debounce.stop()
        self.doc = LosslessMarkdownDocument.from_file(path)
        self._rebuild_live_canvas(preserve_scroll=False)
        self._sync_raw_editor_from_doc()
        self._reset_find_state()
        self._update_dirty_ui(force_emit=True)

    def load_text(
        self,
        text: str,
        path: Path | str | None = None,
        mark_clean: bool = True,
        preserve_scroll: bool = False,
    ) -> None:
        """문자열에서 마크다운 문서를 초기화한다."""
        self._raw_debounce.stop()
        self.doc = LosslessMarkdownDocument.from_text(text, path=path)
        if not mark_clean and self.doc.blocks:
            self.doc.blocks[0].dirty = True
        if self.mode == "raw":
            self._live_canvas_stale = True
        else:
            self._rebuild_live_canvas(preserve_scroll=preserve_scroll)
        self._sync_raw_editor_from_doc()
        self._reset_find_state()
        self._update_dirty_ui(force_emit=True)

    def set_mode(self, mode: str) -> None:
        """뷰 모드를 'live' | 'split' | 'raw' 중 하나로 전환한다."""
        normalized = mode.strip().lower()
        if normalized not in ("live", "split", "raw"):
            raise ValueError(f"지원하지 않는 뷰 모드입니다: {mode}")

        if self._raw_debounce.isActive():
            self._raw_debounce.stop()
            self._flush_raw_editor_to_doc()

        self.mode = normalized
        self.btn_mode_live.setChecked(normalized == "live")
        self.btn_mode_split.setChecked(normalized == "split")
        self.btn_mode_raw.setChecked(normalized == "raw")

        self.live_scroll.setVisible(normalized in ("live", "split"))
        self.raw_editor.setVisible(normalized in ("split", "raw"))
        if normalized in ("live", "split") and self._live_canvas_stale:
            self._rebuild_live_canvas(preserve_scroll=True)
        if normalized == "split":
            total_w = max(600, self.width())
            self.splitter.setSizes([total_w // 2, total_w // 2])
        self._refresh_toolbar_styles()

    def current_text(self) -> str:
        if self._raw_debounce.isActive():
            self._raw_debounce.stop()
            self._flush_raw_editor_to_doc()
        if self.doc is None:
            return ""
        return self.doc.render_text()

    def _clear_live_canvas(self) -> None:
        self._block_cards.clear()
        while self.live_layout.count():
            item = self.live_layout.takeAt(0)
            if item is None:
                continue
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _restore_live_scroll(self, value: int) -> None:
        try:
            bar = self.live_scroll.verticalScrollBar()
            bar.setValue(min(value, bar.maximum()))
        except RuntimeError:
            pass

    def _rebuild_live_canvas(self, preserve_scroll: bool = True) -> None:
        saved_scroll = self.live_scroll.verticalScrollBar().value() if preserve_scroll else 0
        prev_focus = QApplication.focusWidget()
        self._live_canvas_stale = False
        self._clear_live_canvas()
        if self.doc is None:
            return

        for blk in self.doc.blocks:
            if blk.meta.get("leading_blank_only") or not _block_body_without_trailing(blk).strip():
                spacer = QWidget(self.live_column)
                spacer.setFixedHeight(4)
                self.live_layout.addWidget(spacer)
                continue

            card: BaseBlockCard
            if blk.kind == BlockKind.FRONTMATTER:
                card = FrontmatterBlockCard(blk, self._dark, self._commit_block_raw, self.live_column)
            elif blk.kind == BlockKind.ATX_HEADING:
                card = HeadingBlockCard(blk, self._dark, self._commit_block_raw, self.live_column)
            elif blk.kind == BlockKind.BLOCKQUOTE:
                card = TextBlockCard(blk, self._dark, self._commit_block_raw, is_quote=True, parent=self.live_column)
            elif blk.kind == BlockKind.LIST_BLOCK:
                card = ListBlockCard(
                    blk,
                    self._dark,
                    self._commit_task_checkbox,
                    self._commit_block_raw,
                    self.live_column,
                )
            elif blk.kind == BlockKind.GFM_TABLE:
                card = TableBlockCard(blk, self._dark, self._commit_table_cell, self.live_column)
            elif blk.kind == BlockKind.FENCED_MERMAID:
                card = MermaidBlockCard(blk, self._dark, self._commit_mermaid, self.live_column)
            elif blk.kind == BlockKind.FENCED_CODE:
                card = CodeBlockCard(blk, self._dark, self._commit_block_raw, self.live_column)
            else:
                card = TextBlockCard(blk, self._dark, self._commit_block_raw, is_quote=False, parent=self.live_column)

            self._block_cards[blk.block_id] = card
            self.live_layout.addWidget(card)

        self.live_layout.addStretch(1)
        self.live_column.adjustSize()
        self.live_outer.adjustSize()
        if preserve_scroll and saved_scroll > 0:
            QTimer.singleShot(0, lambda v=saved_scroll: self._restore_live_scroll(v))
        if prev_focus is self.raw_editor and QApplication.focusWidget() is not self.raw_editor:
            try:
                self.raw_editor.setFocus()
            except RuntimeError:
                pass

    def _sync_raw_editor_from_doc(self) -> None:
        if self.doc is None or self._syncing_editors:
            return
        self._syncing_editors = True
        try:
            rendered = self.doc.render_text()
            with QSignalBlocker(self.raw_editor):
                cursor_pos = self.raw_editor.textCursor().position()
                self.raw_editor.setPlainText(rendered)
                cur = self.raw_editor.textCursor()
                cur.setPosition(min(cursor_pos, len(rendered)))
                self.raw_editor.setTextCursor(cur)
        finally:
            self._syncing_editors = False

    def _after_live_block_mutated(self) -> None:
        self._sync_raw_editor_from_doc()
        self._update_dirty_ui()
        if self.doc is not None:
            self.content_changed.emit(self.doc.render_text())

    def _commit_block_raw(self, block_id: str, new_body: str) -> None:
        if self.doc is None:
            return
        self.doc.update_block_raw(block_id, new_body)
        self._after_live_block_mutated()

    def _commit_mermaid(self, block_id: str, new_diagram_code: str) -> None:
        if self.doc is None:
            return
        self.doc.update_mermaid_block(block_id, new_diagram_code)
        self._after_live_block_mutated()

    def _commit_table_cell(self, block_id: str, row_idx: int, col_idx: int, new_val: str) -> None:
        if self.doc is None:
            return
        self.doc.update_table_cell(block_id, row_idx, col_idx, new_val)
        self._after_live_block_mutated()

    def _commit_task_checkbox(self, block_id: str, line_offset: int) -> None:
        if self.doc is None:
            return
        self.doc.toggle_task_checkbox(block_id, line_offset)
        self._after_live_block_mutated()

    def _on_raw_editor_text_changed(self) -> None:
        if self._syncing_editors:
            return
        self._raw_debounce.start()

    def _flush_raw_editor_to_doc(self) -> None:
        if self.doc is None or self._syncing_editors:
            return
        target_nl = self.doc.newline
        editor_txt = _normalize_newlines(self.raw_editor.toPlainText(), target_nl)
        if editor_txt == self.doc.render_text():
            return

        # 기존 디스크 충돌 감시 메타·BOM·개행을 보존하면서 변경된 블록만 더티로 표기
        old_slices = [b.raw_slice for b in self.doc.blocks]
        new_blocks = _tokenize_lossless(editor_txt)
        for idx, nb in enumerate(new_blocks):
            if idx >= len(old_slices) or nb.raw_slice != old_slices[idx]:
                nb.dirty = True
        if not any(nb.dirty for nb in new_blocks) and len(new_blocks) != len(old_slices):
            if new_blocks:
                new_blocks[0].dirty = True

        self.doc.blocks = new_blocks
        if self.mode == "raw":
            self._live_canvas_stale = True
        else:
            self._syncing_editors = True
            try:
                self._rebuild_live_canvas(preserve_scroll=True)
            finally:
                self._syncing_editors = False

        self._update_dirty_ui()
        self.content_changed.emit(self.doc.render_text())

    def save(self, backup_dir: Path | str | None = None, force: bool = False) -> bool:
        """현재 문서를 원자적으로 저장한다. 충돌 시 덮어쓰기/다시 불러오기 선택을 제공한다."""
        if self._raw_debounce.isActive():
            self._raw_debounce.stop()
            self._flush_raw_editor_to_doc()

        if self.doc is None or self.doc.source_path is None:
            return False

        try:
            info = self.doc.save_atomic(backup_dir=backup_dir, check_conflict=not force)
        except FileConflictError:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("외부 파일 변경 충돌 감지")
            box.setText("디스크의 기준 파일이 다른 프로그램에서 수정되었습니다.")
            overwrite_btn = box.addButton("내 변경으로 덮어쓰기", QMessageBox.ButtonRole.AcceptRole)
            reload_btn = box.addButton("디스크 파일 다시 불러오기", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
            box.exec()

            clicked = box.clickedButton()
            if clicked is overwrite_btn:
                return self.save(backup_dir=backup_dir, force=True)
            if clicked is reload_btn and self.doc.source_path is not None:
                self.load_file(self.doc.source_path)
            return False

        self._update_dirty_ui(force_emit=True)
        self.saved.emit(str(info["target_path"]))
        return True

    def _reset_find_state(self) -> None:
        self._find_query = ""
        self._find_matches.clear()
        self._find_index = -1
        self.find_count_badge.setText("0 / 0")
        self.raw_editor.setExtraSelections([])
        pal = _palette_for(self._dark)
        for card in self._block_cards.values():
            card.set_find_highlight(False, pal)

    def _compute_matches(self, query: str) -> list[tuple[int, int, str]]:
        if not query or self.doc is None:
            return []
        matches: list[tuple[int, int, str]] = []
        q_low = query.lower()
        q_len = len(query)
        cursor_base = 0
        for blk in self.doc.blocks:
            chunk = blk.raw_slice
            c_low = chunk.lower()
            pos = 0
            while True:
                found = c_low.find(q_low, pos)
                if found < 0:
                    break
                abs_start = cursor_base + found
                matches.append((abs_start, abs_start + q_len, blk.block_id))
                pos = found + max(1, q_len)
            cursor_base += len(chunk)
        return matches

    def find_text(self, query: str, forward: bool = True) -> int:
        """문서 전체에서 검색어를 찾아 총 매치 수를 반환하고 현재 매치를 하이라이트·스크롤한다."""
        if self._raw_debounce.isActive():
            self._raw_debounce.stop()
            self._flush_raw_editor_to_doc()

        if not query:
            self._reset_find_state()
            return 0

        matches = self._compute_matches(query)
        total = len(matches)
        if total == 0:
            self._find_query = query
            self._find_matches = []
            self._find_index = -1
            self.find_count_badge.setText("0 / 0")
            self.raw_editor.setExtraSelections([])
            pal = _palette_for(self._dark)
            for card in self._block_cards.values():
                card.set_find_highlight(False, pal)
            return 0

        if query != self._find_query or self._find_index < 0 or len(self._find_matches) != total:
            self._find_index = 0 if forward else total - 1
        else:
            step = 1 if forward else -1
            self._find_index = (self._find_index + step) % total

        self._find_query = query
        self._find_matches = matches
        self.find_count_badge.setText(f"{self._find_index + 1} / {total}")

        active_start, active_end, active_block_id = matches[self._find_index]
        pal = _palette_for(self._dark)

        # Live 카드 하이라이트 및 스크롤 이동
        for bid, card in self._block_cards.items():
            is_hit = bid == active_block_id
            card.set_find_highlight(is_hit, pal)
            if is_hit:
                self.live_scroll.ensureWidgetVisible(card, 24, 36)

        # Raw 에디터 하이라이트 및 커서 이동 (CRLF 문서는 QPlainTextEdit 내부 LF 오프셋 보정)
        raw_plain = self.raw_editor.toPlainText()
        q_low = query.lower()
        p_low = raw_plain.lower()
        raw_positions: list[tuple[int, int]] = []
        scan_pos = 0
        while True:
            idx_hit = p_low.find(q_low, scan_pos)
            if idx_hit < 0:
                break
            raw_positions.append((idx_hit, idx_hit + len(query)))
            scan_pos = idx_hit + max(1, len(query))

        selections: list[QTextEdit.ExtraSelection] = []
        hit_bg = QColor(pal["find_hit_bg"])
        hit_fg = QColor(pal["find_hit_fg"])
        active_bg = QColor(pal["accent_primary"])

        for m_idx, (rs, re_pos) in enumerate(raw_positions):
            sel = QTextEdit.ExtraSelection()
            fmt = QTextCharFormat()
            is_curr = m_idx == self._find_index
            fmt.setBackground(active_bg if is_curr else hit_bg)
            fmt.setForeground(QColor("#FFFFFF") if is_curr else hit_fg)
            sel.format = fmt
            cur = self.raw_editor.textCursor()
            cur.setPosition(rs)
            cur.setPosition(re_pos, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = cur
            selections.append(sel)
            if is_curr:
                self.raw_editor.setTextCursor(cur)

        self.raw_editor.setExtraSelections(selections)
        return total

    def replace_current(self, query: str, replacement: str) -> int:
        """현재 선택된 매치 1건을 치환하고 치환 건수(0 또는 1)를 반환한다."""
        if not query or self.doc is None:
            return 0
        if self._find_query != query or not self._find_matches or self._find_index < 0:
            if self.find_text(query, forward=True) == 0:
                return 0

        abs_start, abs_end, block_id = self._find_matches[self._find_index]
        blk = self.doc.get_block(block_id)
        local_start = abs_start - blk.start_offset
        local_end = abs_end - blk.start_offset
        if local_start < 0 or local_end > len(blk.raw_slice):
            return 0

        blk.raw_slice = blk.raw_slice[:local_start] + replacement + blk.raw_slice[local_end:]
        blk.dirty = True
        self.doc._recompute_offsets()

        self._rebuild_live_canvas()
        self._sync_raw_editor_from_doc()
        self._update_dirty_ui()
        self.content_changed.emit(self.doc.render_text())
        self.find_text(query, forward=True)
        return 1

    def replace_all(self, query: str, replacement: str) -> int:
        """검색어가 포함된 블록만 골라 일괄 치환하고 총 치환 건수를 반환한다 (미매치 블록 100% 보존)."""
        if not query or self.doc is None:
            return 0
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        total_replaced = 0

        for blk in self.doc.blocks:
            new_slice, count = pattern.subn(lambda _m: replacement, blk.raw_slice)
            if count > 0 and new_slice != blk.raw_slice:
                blk.raw_slice = new_slice
                blk.dirty = True
                total_replaced += count

        if total_replaced > 0:
            self.doc._recompute_offsets()
            self._rebuild_live_canvas()
            self._sync_raw_editor_from_doc()
            self._update_dirty_ui()
            self.content_changed.emit(self.doc.render_text())
            self.find_text(query, forward=True)
        return total_replaced

    def _update_dirty_ui(self, force_emit: bool = False) -> None:
        is_dirty = bool(self.doc is not None and self.doc.is_dirty)
        pal = _palette_for(self._dark)
        if is_dirty:
            self.dirty_badge.setText("● 수정됨")
            self.dirty_badge.setStyleSheet(
                f"color: {pal['accent_primary']}; font-size: 12px; font-weight: 600; padding: 2px 8px;"
            )
        else:
            self.dirty_badge.setText("저장됨")
            self.dirty_badge.setStyleSheet(
                f"color: {pal['text_muted']}; font-size: 12px; font-weight: 500; padding: 2px 8px;"
            )

        if force_emit or is_dirty != self._last_dirty_emitted:
            self._last_dirty_emitted = is_dirty
            self.dirty_changed.emit(is_dirty)

    def _refresh_toolbar_styles(self) -> None:
        pal = _palette_for(self._dark)
        for btn, key in (
            (self.btn_mode_live, "live"),
            (self.btn_mode_split, "split"),
            (self.btn_mode_raw, "raw"),
        ):
            active = self.mode == key
            bg = pal["accent_primary"] if active else pal["bg_elevated"]
            fg = "#FFFFFF" if active else pal["text_secondary"]
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {bg}; color: {fg}; border: 1px solid {pal['border_subtle']}; "
                f"border-radius: 6px; padding: 4px 11px; font-size: 12px; font-weight: 600; }}"
            )

    def apply_theme(self, dark: bool) -> None:
        """다크(True) / 라이트(False) 에디토리얼 팔레트를 전체 캔버스와 블록 카드에 일관 적용한다."""
        self._dark = bool(dark)
        pal = _palette_for(self._dark)

        self.setStyleSheet(
            f"""
            MarkdownLiveEditorWidget {{
                background-color: {pal["bg_base"]};
                color: {pal["text_primary"]};
            }}
            QFrame#MdToolbar, QFrame#MdFindBar {{
                background-color: {pal["bg_surface"]};
                border-bottom: 1px solid {pal["border_subtle"]};
            }}
            QWidget#MdDocumentSheet {{
                background-color: {pal["bg_surface"]};
                border: 1px solid {pal["border_subtle"]};
                border-radius: 12px;
            }}
            QLabel#MdExternalPreviewBadge {{
                color: {pal["text_secondary"]};
                font-size: 12px;
                font-weight: 600;
                padding: 2px 4px;
                background: transparent;
            }}
            QScrollArea {{
                background-color: {pal["bg_base"]};
                border: none;
            }}
            QPlainTextEdit#MdRawEditor {{
                background-color: {pal["code_bg"]};
                color: {pal["text_primary"]};
                border: none;
                border-left: 1px solid {pal["border_subtle"]};
                padding: 14px;
            }}
            QLineEdit {{
                background-color: {pal["bg_elevated"]};
                color: {pal["text_primary"]};
                border: 1px solid {pal["border_subtle"]};
                border-radius: 6px;
                padding: 4px 8px;
            }}
            QPushButton {{
                background-color: {pal["bg_elevated"]};
                color: {pal["text_primary"]};
                border: 1px solid {pal["border_subtle"]};
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 12px;
            }}
            QPlainTextEdit {{
                background-color: {pal["code_bg"]};
                color: {pal["text_primary"]};
                border: 1px solid {pal["border_subtle"]};
                border-radius: 6px;
            }}
            QSplitter::handle {{
                background-color: {pal["border_subtle"]};
            }}
            """
        )
        self.live_outer.setStyleSheet(f"background-color: {pal['bg_base']};")
        self._refresh_toolbar_styles()
        self._update_dirty_ui()

        for card in self._block_cards.values():
            card.refresh_theme(self._dark)
