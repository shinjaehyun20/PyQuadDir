"""Zero-dependency structured block and table editor for HTML documents.

Extracts editable leaf text spans (headings, paragraphs, list items, links,
and table cells) with exact character offsets in the normalized HTML string so
saving replaces only changed text spans while preserving 100% of CSS, scripts,
attributes, tag formatting, indentation, and original line endings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape as html_escape
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple


SKIP_TAGS = frozenset({"style", "script", "svg", "noscript", "template", "head", "title"})
BLOCK_TAGS = frozenset({
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "li", "dt", "dd", "figcaption", "blockquote", "caption", "label",
    "a", "button",
})
TAG_LABELS = {
    "h1": "제목 1", "h2": "제목 2", "h3": "제목 3",
    "h4": "제목 4", "h5": "제목 5", "h6": "제목 6",
    "p": "문단", "li": "목록", "dt": "용어", "dd": "설명",
    "figcaption": "캡션", "blockquote": "인용", "caption": "표 제목",
    "label": "라벨", "a": "링크", "button": "버튼",
    "th": "머리셀", "td": "셀", "span": "텍스트", "div": "블록",
}


@dataclass(frozen=True)
class HtmlTextBlock:
    id: int
    tag: str
    label: str
    text: str
    start: int
    end: int
    in_table: bool = False


@dataclass
class HtmlTableCell:
    row: int
    col: int
    tag: str
    blocks: List[HtmlTextBlock] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(b.text for b in self.blocks)


@dataclass
class HtmlTableBlock:
    index: int
    label: str
    rows: List[List[HtmlTableCell]] = field(default_factory=list)

    @property
    def col_count(self) -> int:
        return max((len(r) for r in self.rows), default=0)


class _SpanHTMLParser(HTMLParser):
    def __init__(self, source: str):
        super().__init__(convert_charrefs=False)
        self.source = source
        # Precompute line start offsets so (lineno, offset) maps accurately to index.
        self._line_starts: List[int] = [0]
        idx = source.find("\n")
        while idx != -1:
            self._line_starts.append(idx + 1)
            idx = source.find("\n", idx + 1)

        self.tag_stack: List[str] = []
        self.skip_depth = 0
        self.blocks: List[HtmlTextBlock] = []
        self.tables: List[HtmlTableBlock] = []
        self._active_table: Optional[HtmlTableBlock] = None
        self._table_stack: List[HtmlTableBlock] = []
        self._active_row: Optional[List[HtmlTableCell]] = None
        self._active_cell: Optional[HtmlTableCell] = None
        self._next_id = 0
        self._pending_span: Optional[Tuple[int, int, str, List[str]]] = None

    def _offset(self) -> int:
        line, col = self.getpos()
        base = self._line_starts[line - 1] if 1 <= line <= len(self._line_starts) else len(self.source)
        return base + col

    def _flush_pending(self) -> None:
        if self._pending_span is None:
            return
        start, end, tag, parts = self._pending_span
        self._pending_span = None
        raw_slice = self.source[start:end]
        text = "".join(parts)
        if not text.strip():
            return
        # Trim outer whitespace only from the editable span so indentation stays intact.
        lead = len(raw_slice) - len(raw_slice.lstrip())
        trail = len(raw_slice) - len(raw_slice.rstrip())
        adj_start = start + lead
        adj_end = end - trail if trail else end
        if adj_start >= adj_end:
            return
        decoded_trimmed = text.strip()
        label = TAG_LABELS.get(tag, tag.upper())
        block = HtmlTextBlock(
            id=self._next_id,
            tag=tag,
            label=label,
            text=decoded_trimmed,
            start=adj_start,
            end=adj_end,
            in_table=self._active_cell is not None,
        )
        self._next_id += 1
        self.blocks.append(block)
        if self._active_cell is not None:
            self._active_cell.blocks.append(block)

    def _append_piece(self, piece_start: int, piece_end: int, decoded: str) -> None:
        if self.skip_depth > 0 or piece_end <= piece_start:
            return
        tag = self.tag_stack[-1] if self.tag_stack else "text"
        if tag not in BLOCK_TAGS and tag not in ("th", "td", "span", "div", "strong", "em", "b", "i", "small", "mark", "code", "li"):
            if not self._active_cell:
                # Still permit direct leaf text in custom elements only if non-empty
                pass
        if self._pending_span is not None and self._pending_span[1] == piece_start and self._pending_span[2] == tag:
            self._pending_span = (self._pending_span[0], piece_end, tag, self._pending_span[3] + [decoded])
        else:
            self._flush_pending()
            self._pending_span = (piece_start, piece_end, tag, [decoded])

    def handle_starttag(self, tag: str, attrs) -> None:
        self._flush_pending()
        t = tag.lower()
        self.tag_stack.append(t)
        if t in SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return
        if t == "table":
            tbl = HtmlTableBlock(index=len(self.tables) + 1, label=f"표 {len(self.tables) + 1}")
            self.tables.append(tbl)
            self._table_stack.append(tbl)
            self._active_table = tbl
        elif t == "tr" and self._active_table is not None:
            self._active_row = []
            self._active_table.rows.append(self._active_row)
        elif t in ("th", "td") and self._active_row is not None:
            cell = HtmlTableCell(row=len(self._active_table.rows) - 1, col=len(self._active_row), tag=t)
            self._active_row.append(cell)
            self._active_cell = cell

    def handle_startendtag(self, tag: str, attrs) -> None:
        self._flush_pending()

    def handle_endtag(self, tag: str) -> None:
        self._flush_pending()
        t = tag.lower()
        if t in SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
        if t in self.tag_stack:
            while self.tag_stack:
                popped = self.tag_stack.pop()
                if popped == t:
                    break
        if self.skip_depth > 0:
            return
        if t in ("th", "td"):
            self._active_cell = None
        elif t == "tr":
            self._active_row = None
        elif t == "table" and self._table_stack:
            self._table_stack.pop()
            self._active_table = self._table_stack[-1] if self._table_stack else None

    def handle_data(self, data: str) -> None:
        if not data or self.skip_depth > 0:
            return
        start = self._offset()
        self._append_piece(start, start + len(data), data)

    def handle_entityref(self, name: str) -> None:
        if self.skip_depth > 0:
            return
        from html import unescape
        raw = f"&{name};"
        start = self._offset()
        self._append_piece(start, start + len(raw), unescape(raw))

    def handle_charref(self, name: str) -> None:
        if self.skip_depth > 0:
            return
        from html import unescape
        raw = f"&#{name};"
        start = self._offset()
        self._append_piece(start, start + len(raw), unescape(raw))

    def handle_comment(self, data: str) -> None:
        self._flush_pending()

    def handle_decl(self, decl: str) -> None:
        self._flush_pending()

    def handle_pi(self, data: str) -> None:
        self._flush_pending()

    def finalize(self) -> None:
        self._flush_pending()


class HtmlEditableModel:
    """Parse an HTML string into editable text blocks and table grids."""

    def __init__(self, html_text: str):
        self.source = html_text
        parser = _SpanHTMLParser(html_text)
        parser.feed(html_text)
        parser.close()
        parser.finalize()
        self.blocks: List[HtmlTextBlock] = parser.blocks
        self.non_table_blocks: List[HtmlTextBlock] = [b for b in self.blocks if not b.in_table]
        self.tables: List[HtmlTableBlock] = parser.tables

    @staticmethod
    def apply_edits(original_html: str, edits_by_span: Dict[Tuple[int, int], str]) -> str:
        """Replace {(start, end): new_text} spans in reverse order without touching markup."""
        if not edits_by_span:
            return original_html
        out = original_html
        for (start, end), new_text in sorted(edits_by_span.items(), key=lambda item: item[0][0], reverse=True):
            if 0 <= start <= end <= len(out):
                out = out[:start] + html_escape(new_text, quote=False) + out[end:]
        return out
