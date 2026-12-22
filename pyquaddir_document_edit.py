"""Explicit, conflict-checked editing of text and existing Office body text."""

import codecs
import copy
import difflib
import io
import os
import re
import shutil
import tempfile
import threading
import zipfile
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from xml.parsers import expat
from xml.sax.saxutils import escape


TEXT_EXTENSIONS = set((
    ".txt .md .py .js .ts .jsx .tsx .html .htm .xhtml .css .json .xml .yaml .yml "
    ".ini .cfg .conf .log .bat .cmd .ps1 .sh .csv .tsv .sql .c .cpp .h .java .cs "
    ".go .rs .toml .env"
).split())
OFFICE_EXTENSIONS = {".hwpx", ".docx", ".pptx"}
_WORD_NS = {
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
}
_HWP_NS = {"http://www.hancom.co.kr/hwpml/2011/paragraph"}
_SECTION = re.compile(r"Contents/section(\d+)\.xml\Z")
_HWP_THUMB = re.compile(r"Preview/PrvImage\.(?:png|bmp|jpe?g|gif|tiff?|webp)\Z", re.I)
_TAG_END = re.compile(br'''(?:[^>"']|"[^"]*"|'[^']*')*>''')
_SAVE_LOCK = threading.RLock()


class DocumentEditError(ValueError):
    """An error that can be shown in the editor without losing a draft."""


class FileChangedError(DocumentEditError):
    pass


@dataclass(frozen=True)
class TextSegment:
    label: str
    text: str
    part: str = ""
    start: int = 0
    content_start: int = 0
    end: int = 0
    tag: bytes = b""
    layout_offset: int = 0
    slide: int = 0
    table_idx: int = 0
    row_idx: int = 0
    col_idx: int = 0
    para_idx: int = 0
    run_idx: int = 0


def _extension(path):
    p = Path(path)
    return p.suffix.lower() or p.name.lower()


def supports_edit(path):
    return bool(path and _extension(path) in TEXT_EXTENSIONS | OFFICE_EXTENSIONS
                and Path(path).is_file())


def _decode_text(data):
    for bom, encoding in ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"),
                          (codecs.BOM_UTF16_BE, "utf-16-be"), (b"", "utf-8"), (b"", "cp949")):
        if not data.startswith(bom):
            continue
        try:
            value = data[len(bom):].decode(encoding)
        except UnicodeDecodeError:
            if bom:
                raise DocumentEditError("파일의 바이트 순서 표시와 문자 인코딩이 일치하지 않습니다.")
            continue
        if "\0" in value:
            raise DocumentEditError("바이너리 데이터를 포함하는 파일입니다.")
        return value, encoding, bom
    raise DocumentEditError("문자 인코딩을 판별할 수 없습니다.")


def _normalize(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _restore_endings(original, value):
    endings = re.findall(r"\r\n|\r|\n", original)
    lines = value.split("\n")
    if not endings:
        return os.linesep.join(lines)
    if len(set(endings)) == 1:
        return endings[0].join(lines)
    # Preserve the separators attached to matching lines, even after insertion.
    result = [endings[0]] * (len(lines) - 1)
    matcher = difflib.SequenceMatcher(None, _normalize(original).split("\n"), lines)
    for _, a, b, c, d in matcher.get_opcodes():
        for i in range(c, min(d, len(result))):
            result[i] = endings[min(a + min(i - c, max(0, b - a - 1)), len(endings) - 1)]
    return "".join(s + e for s, e in zip(lines, result + [""]))


def _tag_end(data, start):
    # '>' inside a quoted attribute does not end a start tag.
    match = _TAG_END.match(data, start)
    if not match:
        raise DocumentEditError("XML 시작 태그를 읽을 수 없습니다.")
    return match.end()


def _xml_segments(part, data, word, layout_base=0):
    declaration = re.match(br"(?:\xef\xbb\xbf)?<\?xml\s+[^?]*\?>", data[:256], re.I)
    encoding = re.search(br'''encoding\s*=\s*["']([^"']+)''', declaration[0], re.I) if declaration else None
    if b"\0" in data[:32] or (encoding and encoding[1].lower() not in (b"utf-8", b"utf8")):
        raise DocumentEditError("이 문서의 본문 XML은 UTF-8 형식이 아닙니다.")
    parser = expat.ParserCreate(namespace_separator=" ")
    presentation = part.startswith("ppt/slides/")
    namespaces = _WORD_NS if word else _HWP_NS
    if presentation:
        namespaces = {"http://schemas.openxmlformats.org/drawingml/2006/main",
                      "http://purl.oclc.org/ooxml/drawingml/main"}
    nodes, paragraphs, cells, preview = [], [], [], []
    layout = io.StringIO()
    rows, cell_paragraphs = [], []
    table_ids, row_indices, col_indices = [], [], []
    next_table_id = 0
    outer_paragraphs = 0
    paragraph_count = cell_count = depth = 0
    text_depth = None
    pending = None
    section = "" if word or presentation else f"구역 {int(_SECTION.fullmatch(part)[1]) + 1} · "

    def start(name, attrs):
        nonlocal depth, paragraph_count, cell_count, pending, text_depth, outer_paragraphs, next_table_id
        depth += 1
        if pending:
            pending["mixed"] = True
        ns, _, tag = name.rpartition(" ")
        if ns not in namespaces:
            return
        if tag == "tbl":
            next_table_id += 1
            table_ids.append(next_table_id)
            rows.append(0)
            row_indices.append(-1)
            col_indices.append(-1)
        if tag == "tr" and rows:
            if rows[-1]:
                layout.write("\n")
            rows[-1] += 1
            row_indices[-1] = rows[-1] - 1
            col_indices[-1] = -1
        if tag == "tc":
            cell_count += 1
            cells.append(cell_count)
            if col_indices:
                col_indices[-1] += 1
            layout.write("<")
            cell_paragraphs.append(0)
        if tag == "p":
            if cell_paragraphs:
                if cell_paragraphs[-1]:
                    layout.write(" ")
                cell_paragraphs[-1] += 1
            else:
                if outer_paragraphs:
                    layout.write("\n")
                outer_paragraphs += 1
            if paragraph_count:
                preview.append("\n")
            paragraph_count += 1
            paragraphs.append([paragraph_count, 0])
        if paragraphs and tag in {"tab", "br", "cr", "lineBreak"}:
            control = "\t" if tag == "tab" else "\n"
            preview.append(control)
            layout.write(control)
        if tag == "t" and paragraphs and not pending:
            text_depth = depth
            paragraphs[-1][1] += 1
            para, run = paragraphs[-1]
            t_idx = table_ids[-1] if table_ids else 0
            r_idx = row_indices[-1] if (table_ids and row_indices[-1] >= 0) else 0
            c_idx = col_indices[-1] if (table_ids and col_indices[-1] >= 0) else 0
            cell = f"표 셀 {cells[-1]} ({r_idx + 1}행 {c_idx + 1}열) · " if t_idx else (f"표 셀 {cells[-1]} · " if cells else "")
            offset = parser.CurrentByteIndex
            pending = dict(depth=depth, start=offset, content=_tag_end(data, offset), raw=[],
                           layout_offset=layout_base + layout.tell(),
                           mixed=False, label=f"{section}{cell}문단 {para} · 텍스트 {run}",
                           table_idx=t_idx, row_idx=r_idx, col_idx=c_idx, para_idx=para, run_idx=run)

    def end(name):
        nonlocal depth, pending, text_depth
        ns, _, tag = name.rpartition(" ")
        if pending and pending["depth"] == depth:
            if not pending["mixed"]:
                a, b = pending["start"], pending["content"]
                start_tag = data[a:b]
                self_closed = start_tag.endswith(b"/>")
                end_offset = b if self_closed else parser.CurrentByteIndex
                tag_name = re.match(br"<([^\s/>]+)", start_tag)[1] if self_closed else b""
                nodes.append(TextSegment(pending["label"], "".join(pending["raw"]),
                                         part, a, b, end_offset, tag_name, pending["layout_offset"],
                                         table_idx=pending["table_idx"], row_idx=pending["row_idx"],
                                         col_idx=pending["col_idx"], para_idx=pending["para_idx"],
                                         run_idx=pending["run_idx"]))
            pending = None
            text_depth = None
        if ns in namespaces:
            if tag == "p":
                paragraphs.pop()
            elif tag == "tc":
                cells.pop()
                cell_paragraphs.pop()
                layout.write(">")
            elif tag == "tbl":
                rows.pop()
                table_ids.pop()
                row_indices.pop()
                col_indices.pop()
        depth -= 1

    def mark_mixed(*args):
        if pending:
            pending["mixed"] = True

    def characters(text):
        if pending:
            pending["raw"].append(text)
        if depth == text_depth:
            preview.append(text)
            layout.write(text)

    def reject_doctype(*args):
        raise DocumentEditError("문서 본문에 지원하지 않는 XML 문서 형식 선언이 있습니다.")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = characters
    parser.CommentHandler = parser.ProcessingInstructionHandler = mark_mixed
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.Parse(data, True)
    return nodes, "".join(preview), layout.getvalue()


def _updated_hwpx_preview(raw, layout, changes):
    """Keep the producer's row markup when its text matches a body prefix."""
    original, encoding, bom = _decode_text(raw)
    # Hancom may write only the first portion of a document and format empty
    # paragraphs differently. Align by document order, never by searching for
    # the replacement string (which may occur in multiple cells).
    def glyph_positions(text):
        return [i for i, c in enumerate(text) if not c.isspace() and c not in "<>"]

    # The existing preview is normally small. Only walk the body up to the
    # matching prefix, avoiding a second index of an entire large document.
    cached = glyph_positions(original)
    body = []
    for i, c in enumerate(layout):
        if not c.isspace() and c not in "<>":
            body.append(i)
            if len(body) > len(cached):
                break
    aligned = bool(cached) and len(body) >= len(cached) and all(
        layout[j] == original[k] for j, k in zip(body, cached)
    )
    changes = sorted(changes, key=lambda item: (item[0].layout_offset, item[0].start))
    patches = []
    if aligned:
        for node, value in changes:
            offset = node.layout_offset
            k = bisect_left(body, offset)
            if len(body) > len(cached) and offset >= body[-1]:
                continue  # This segment is beyond the producer's preview.
            if k >= len(cached) or body[k] >= offset + len(node.text):
                aligned = False
                break
            start = cached[k] - (body[k] - offset)
            end = start + len(node.text)
            if start < 0 or (patches and start < patches[-1][1]) or original[start:end] != node.text:
                aligned = False
                break
            patches.append((start, end, value))
    if aligned:
        result = original
    else:
        # A stale cache, an empty run or an interrupted match has no reliable
        # byte location. Build a fresh preview from ordered paragraphs and
        # <cell><cell> rows, preserving text across adjacent styled runs.
        result = layout
        patches = [(node.layout_offset, node.layout_offset + len(node.text), value)
                   for node, value in changes]
    for start, end, value in reversed(patches):
        result = result[:start] + value + result[end:]
    if not aligned:
        result = _restore_endings(original, result)
    try:
        return bom + result.encode(encoding)
    except UnicodeEncodeError as exc:
        raise DocumentEditError(f"내장 미리보기에 입력한 문자를 {encoding}으로 저장할 수 없습니다.") from exc


def _render_segment(data, node, value, word):
    if re.search(r"[\x00-\x08\x0a-\x1f\ud800-\udfff\ufffe\uffff]", value) or "\t" in value:
        raise DocumentEditError("문서 텍스트는 한 줄씩 수정하세요. 줄바꿈과 탭은 서식 편집이 필요합니다.")
    opening = data[node.start:node.content_start]
    if node.tag:
        opening = opening[:-2] + b">"
    if word and value != value.strip(" "):
        if re.search(br"\sxml:space\s*=", opening):
            opening = re.sub(br'''(\sxml:space\s*=\s*)(["'])default\2''',
                             br'\1"preserve"', opening)
        else:
            opening = opening[:-1] + b' xml:space="preserve">'
    closing = b"</" + node.tag + b">" if node.tag else b""
    return opening + escape(value).encode("utf-8") + closing


def _check_thumbnail_references(package, thumbnails):
    """Reject referenced image parts and signed XML before invalidating a cache."""
    basenames = tuple(name.rsplit("/", 1)[-1].casefold() for name in thumbnails)

    def check(value):
        reference = unquote(value).casefold()
        if any(name in reference for name in basenames):
            raise DocumentEditError("표지 미리보기 그림을 문서 자원으로 참조하고 있습니다. 한글 편집기로 여세요.")

    def unsupported(*args):
        raise DocumentEditError("문서의 자원 참조를 확인할 수 없습니다. 한글 편집기로 여세요.")

    for info in package.infolist():
        if not info.filename.lower().endswith((".xml", ".hpf", ".rels", ".rdf", ".opf", ".svg")):
            continue
        parser = expat.ParserCreate(namespace_separator=" ")
        # Some metadata represents a resource URI as element text instead of
        # an attribute. Accumulate its lexical text across entity boundaries.
        part_text = []

        def start(name, attrs):
            ns, _, tag = name.rpartition(" ")
            if tag == "Signature" and ns.startswith("http://www.w3.org/2000/09/xmldsig"):
                raise DocumentEditError("전자 서명된 문서입니다. 한글 편집기로 여세요.")
            for value in attrs.values():
                check(value)
            part_text.clear()

        def end(name):
            ns, _, tag = name.rpartition(" ")
            if not (ns in _HWP_NS and tag == "t"):
                check("".join(part_text))
            part_text.clear()

        parser.StartElementHandler = start
        parser.EndElementHandler = end
        parser.CharacterDataHandler = part_text.append
        parser.StartDoctypeDeclHandler = unsupported
        try:
            with package.open(info) as source:
                parser.ParseFile(source)
        except expat.ExpatError as exc:
            raise DocumentEditError("문서의 자원 참조를 읽을 수 없습니다. 한글 편집기로 여세요.") from exc


class EditableDocument:
    """A file snapshot with addressable text segments; save accepts {index: text}."""

    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)
        self.kind = _extension(self.path)
        if self.kind not in OFFICE_EXTENSIONS | TEXT_EXTENSIONS:
            raise DocumentEditError("이 형식은 인라인 편집을 지원하지 않습니다.")
        size_limit = (64 if self.kind in OFFICE_EXTENSIONS else 4) * 1024 * 1024
        if self.path.stat().st_size > size_limit:
            raise DocumentEditError(f"{size_limit // 1024 // 1024} MB를 초과합니다. 전용 편집기로 여세요.")
        self._load(self.path.read_bytes())

    def _load(self, raw):
        self.original = raw
        self.segments = []
        self.thumbnails = set()
        if self.kind not in OFFICE_EXTENSIONS:
            self.text, self.encoding, self.bom = _decode_text(raw)
            self.segments = [TextSegment("파일 전체", _normalize(self.text))]
            return
        with zipfile.ZipFile(io.BytesIO(raw)) as package:
            names = package.namelist()
            infos = package.infolist()
            if len(names) != len(set(names)) or any(i.flag_bits & 1 for i in infos):
                raise DocumentEditError("암호화 또는 중복 항목이 있는 문서입니다.")
            if sum(i.file_size for i in infos) > 256 * 1024 * 1024:
                raise DocumentEditError("압축 해제 크기가 256 MB를 초과합니다. 전용 편집기로 여세요.")
            if any(n.lower().startswith(("_xmlsignatures/", "meta-inf/signatures/")) or
                   n.lower().endswith(("documentsignatures.xml", "/signatures.xml")) for n in names):
                raise DocumentEditError("전자 서명된 문서는 전용 편집기로 여세요.")
            word = self.kind == ".docx"
            if self.kind == ".hwpx":
                self.thumbnails = {name for name in names if _HWP_THUMB.fullmatch(name)}
            parts = (["word/document.xml"] if word and "word/document.xml" in names else
                     sorted((n for n in names if not word and _SECTION.fullmatch(n)),
                            key=lambda n: int(_SECTION.fullmatch(n)[1])))
            if self.kind == ".pptx":
                from pyquaddir_render import slides
                parts = slides(package)
            if not parts:
                raise DocumentEditError("문서 본문을 찾을 수 없습니다.")
            preview, layouts = [], []
            layout_base = 0
            for number, part in enumerate(parts, 1):
                nodes, text, layout = _xml_segments(part, package.read(part), word, layout_base)
                if self.kind == ".pptx":
                    from dataclasses import replace
                    nodes = [replace(node, label=f"슬라이드 {number} · {node.label}", slide=number) for node in nodes]
                self.segments.extend(nodes)
                preview.append(text)
                layouts.append(layout)
                layout_base += len(layout) + 1
            self.preview = "\n".join(preview)
            self._layout = "\n".join(layouts)

    def _encoded(self, edits):
        if self.kind not in OFFICE_EXTENSIONS:
            value = _restore_endings(self.text, edits[0])
            try:
                return self.bom + value.encode(self.encoding)
            except UnicodeEncodeError as exc:
                raise DocumentEditError(f"입력한 문자 중 {self.encoding}으로 저장할 수 없는 문자가 있습니다.") from exc
        per_part = {}
        for index, value in edits.items():
            node = self.segments[index]
            per_part.setdefault(node.part, []).append((node, value))
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.original)) as src, zipfile.ZipFile(output, "w") as dest:
            dest.comment = src.comment
            if self.thumbnails:
                _check_thumbnail_references(src, self.thumbnails)
            for info in src.infolist():
                if info.filename in self.thumbnails:
                    continue
                data = src.read(info)
                if info.filename in per_part:
                    chunks, offset = [], 0
                    for node, value in sorted(per_part[info.filename], key=lambda item: item[0].start):
                        chunks.extend((data[offset:node.start], _render_segment(data, node, value,
                                                                                self.kind == ".docx")))
                        offset = node.end
                    data = b"".join(chunks) + data[offset:]
                elif self.kind == ".hwpx" and info.filename == "Preview/PrvText.txt":
                    data = _updated_hwpx_preview(data, self._layout,
                                                 [(self.segments[i], value) for i, value in edits.items()])
                dest.writestr(copy.copy(info), data)
        return output.getvalue()

    def _check_source(self):
        if self.path.read_bytes() != self.original:
            raise FileChangedError("편집을 시작한 뒤 원본이 변경되었습니다. 초안 내용을 복사한 뒤 다시 여세요.")

    def save(self, changes):
        if any(not isinstance(i, int) or not 0 <= i < len(self.segments) for i in changes):
            raise DocumentEditError("문서에 존재하지 않는 텍스트 위치입니다.")
        edits = {i: v for i, v in changes.items() if self.segments[i].text != v}
        if not edits:
            return False
        with _SAVE_LOCK:
            self._check_source()
            data = self._encoded(edits)
            fd, name = tempfile.mkstemp(dir=self.path.parent, prefix=".pyquaddir-", suffix=".tmp")
            try:
                with os.fdopen(fd, "wb") as output:
                    output.write(data)
                    output.flush()
                    os.fsync(output.fileno())
                shutil.copymode(self.path, name)
                self._check_source()
                os.replace(name, self.path)
            finally:
                Path(name).unlink(missing_ok=True)
            if self.kind in OFFICE_EXTENSIONS:
                self._load(data)
            else:
                self.original = data
                self.text = data[len(self.bom):].decode(self.encoding)
                self.segments = [TextSegment("파일 전체", _normalize(self.text))]
        return True


def read_document_preview(path, max_chars=12000):
    doc = EditableDocument(path)
    if doc.kind not in OFFICE_EXTENSIONS:
        return doc.segments[0].text[:max_chars]
    return doc.preview[:max_chars]


def __getattr__(name):
    """Keep the document model usable by the CLI and on systems without Qt."""
    if name != "DocumentEditPane":
        raise AttributeError(name)
    from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
    from PyQt6.QtGui import QFont, QKeySequence, QShortcut
    from PyQt6.QtWidgets import (
        QAbstractItemView, QComboBox, QFrame, QHeaderView, QHBoxLayout, QLabel, QLineEdit,
        QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter,
        QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget,
    )

    class DocumentEditPane(QWidget):
        saved = pyqtSignal(str)

        def __init__(self, parent, on_finished):
            super().__init__(parent)
            self._host = parent
            self._on_finished = on_finished
            self.target_path = ""
            self._preview = True
            self.document = None
            self._changes = {}
            self._hidden_siblings = []
            self._active_slide = 1
            self._connected_page_spin = None
            self._html_model = None
            self._html_edits = {}
            self._syncing_structured = False
            self._active_cell_table = None
            self._active_cell_item = None
            self._active_cell_meta = None
            self._editor_styled = False

            self.edit_button = QToolButton(parent)
            self.edit_button.setText("본문 편집")
            self.edit_button.setToolTip("선택한 파일을 미리 보기 창에서 편집")
            self.edit_button.clicked.connect(self.begin_edit)
            self.edit_button.hide()

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            self.header_frame = QFrame(self)
            self.header_frame.setObjectName("DocEditHeader")
            hdr_layout = QVBoxLayout(self.header_frame)
            hdr_layout.setContentsMargins(14, 10, 14, 8)
            hdr_layout.setSpacing(2)
            self.file_label = QLabel(self.header_frame)
            self.file_label.setObjectName("DocEditFileLabel")
            self.file_label.setWordWrap(True)
            self.file_label.setTextFormat(Qt.TextFormat.PlainText)
            hdr_layout.addWidget(self.file_label)
            self.scope_label = QLabel(self.header_frame)
            self.scope_label.setObjectName("DocEditScopeLabel")
            self.scope_label.setWordWrap(True)
            hdr_layout.addWidget(self.scope_label)
            layout.addWidget(self.header_frame)

            self.mode_tabs = QTabWidget()
            self.mode_tabs.setObjectName("DocEditModeTabs")
            self.structured_splitter = QSplitter(Qt.Orientation.Vertical)
            self.structured_splitter.setChildrenCollapsible(False)
            self.structured_splitter.setHandleWidth(8)

            self.structured_scroll = QScrollArea()
            self.structured_scroll.setWidgetResizable(True)
            self.structured_host = QWidget()
            self.structured_layout = QVBoxLayout(self.structured_host)
            self.structured_layout.setContentsMargins(6, 10, 6, 6)
            self.structured_layout.setSpacing(6)
            self.structured_scroll.setWidget(self.structured_host)
            self.structured_splitter.addWidget(self.structured_scroll)

            self.cell_detail_panel = QWidget()
            self.cell_detail_panel.setObjectName("CellDetailPanel")
            cd_layout = QVBoxLayout(self.cell_detail_panel)
            cd_layout.setContentsMargins(6, 6, 6, 4)
            cd_layout.setSpacing(4)
            cd_hdr = QHBoxLayout()
            cd_hdr.setContentsMargins(0, 0, 0, 0)
            cd_hdr.setSpacing(6)
            self.cell_detail_title = QLabel("선택한 셀 상세 편집")
            self.cell_detail_title.setWordWrap(True)
            self.cell_detail_title.setStyleSheet("font-weight: 700; font-size: 12.5px;")
            cd_hdr.addWidget(self.cell_detail_title, 1)
            self.cell_detail_expand_btn = QPushButton("상세창 확대")
            self.cell_detail_expand_btn.setObjectName("CellDetailExpandBtn")
            self.cell_detail_expand_btn.setCheckable(True)
            self.cell_detail_expand_btn.setStyleSheet("font-size: 11px; padding: 2px 8px;")
            self.cell_detail_expand_btn.toggled.connect(self._toggle_cell_detail_expanded)
            cd_hdr.addWidget(self.cell_detail_expand_btn, 0)
            cd_layout.addLayout(cd_hdr)
            self.cell_detail_hint = QLabel("표의 셀을 클릭하면 전체 내용을 줄 단위로 넓게 수정할 수 있습니다.")
            self.cell_detail_hint.setWordWrap(True)
            self.cell_detail_hint.setStyleSheet("font-size: 11px; color: #64748B;")
            cd_layout.addWidget(self.cell_detail_hint)
            self.cell_detail_editor = QPlainTextEdit()
            self.cell_detail_editor.setObjectName("CellDetailEditor")
            self.cell_detail_editor.setMinimumHeight(150)
            self.cell_detail_editor.setAccessibleName("선택한 표 셀 상세 편집")
            self.cell_detail_editor.setStyleSheet("font-size: 12.5px;")
            self.cell_detail_editor.textChanged.connect(self._on_cell_detail_changed)
            cd_layout.addWidget(self.cell_detail_editor, 1)
            self.cell_detail_panel.hide()
            self.structured_splitter.addWidget(self.cell_detail_panel)

            self.raw_tab = QWidget()
            self.raw_tab.setObjectName("DocEditRawTab")
            raw_layout = QVBoxLayout(self.raw_tab)
            raw_layout.setContentsMargins(12, 10, 12, 8)
            raw_layout.setSpacing(6)
            self.selector = QComboBox()
            self.selector.setAccessibleName("수정할 문단과 텍스트")
            self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.selector.setMinimumContentsLength(10)
            self.selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.selector.currentIndexChanged.connect(self._select)
            raw_layout.addWidget(self.selector)
            self.editor = QPlainTextEdit()
            self.editor.setObjectName("DocPlainEditor")
            self.editor.setMinimumWidth(0)
            self.editor.setAccessibleName("선택한 본문 편집")
            self.editor.textChanged.connect(self._capture)
            raw_layout.addWidget(self.editor, 1)

            self.mode_tabs.addTab(self.structured_splitter, "전체 보기·편집")
            self.mode_tabs.addTab(self.raw_tab, "단일 항목 / 코드")
            self.mode_tabs.currentChanged.connect(self._on_mode_tab_changed)
            layout.addWidget(self.mode_tabs, 1)

            self.footer_frame = QFrame(self)
            self.footer_frame.setObjectName("DocEditFooter")
            actions = QHBoxLayout(self.footer_frame)
            actions.setContentsMargins(12, 8, 12, 10)
            actions.setSpacing(8)
            self.status_label = QLabel(self.footer_frame)
            self.status_label.setObjectName("DocEditStatusPill")
            self.status_label.setTextFormat(Qt.TextFormat.PlainText)
            self.status_label.setWordWrap(False)
            actions.addWidget(self.status_label)
            actions.addStretch(1)
            self.copy_button = QPushButton("사본 저장", self.footer_frame)
            self.copy_button.setObjectName("DocEditCopyBtn")
            self.copy_button.clicked.connect(self.save_copy)
            actions.addWidget(self.copy_button)
            self.cancel_button = QPushButton("편집 취소", self.footer_frame)
            self.cancel_button.setObjectName("DocEditCancelBtn")
            self.cancel_button.clicked.connect(self.request_leave)
            actions.addWidget(self.cancel_button)
            self.save_button = QPushButton("저장", self.footer_frame)
            self.save_button.setObjectName("DocEditSaveBtn")
            self.save_button.clicked.connect(self.save_document)
            actions.addWidget(self.save_button)
            layout.addWidget(self.footer_frame)
            shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.save_document)
            self.hide()

        def _ensure_editor_styled(self):
            if self._editor_styled:
                return
            self._editor_styled = True
            ed_font = QFont("Consolas")
            ed_font.setFamilies(["Consolas", "Malgun Gothic"])
            ed_font.setPixelSize(13)
            self.editor.setFont(ed_font)
            self.editor.setTabStopDistance(28.0)
            self.editor.document().setDocumentMargin(6)

        def apply_theme(self, dark_mode):
            dark = bool(dark_mode)
            if dark:
                bg_base, bg_hdr, bg_editor, bd = "#111318", "#181B22", "#151820", "#2A2F3D"
                fg, fg_muted = "#ECEFF4", "#A7B0C0"
                pill_bg, pill_fg, pill_bd = "#422006", "#FDE68A", "#92400E"
                btn_bg, btn_fg, btn_bd = "#222631", "#ECEFF4", "#334155"
                btn_hover = "#2D3342"
            else:
                bg_base, bg_hdr, bg_editor, bd = "#F3F5F8", "#FFFFFF", "#FFFFFF", "#DFE3EC"
                fg, fg_muted = "#161922", "#4A5365"
                pill_bg, pill_fg, pill_bd = "#FEF3C7", "#92400E", "#F59E0B"
                btn_bg, btn_fg, btn_bd = "#FFFFFF", "#161922", "#CBD5E1"
                btn_hover = "#F1F5F9"
            self.setStyleSheet(
                f"""
                DocumentEditPane {{
                    background-color: {bg_base};
                }}
                QTabWidget#DocEditModeTabs::pane {{
                    border: none;
                    background-color: {bg_base};
                }}
                QWidget#DocEditRawTab {{
                    background-color: {bg_base};
                }}
                QFrame#DocEditHeader {{
                    background-color: {bg_hdr};
                    border-bottom: 1px solid {bd};
                }}
                QLabel#DocEditFileLabel {{
                    color: {fg};
                    font-size: 13px;
                    font-weight: 700;
                    background: transparent;
                }}
                QLabel#DocEditScopeLabel {{
                    color: {fg_muted};
                    font-size: 11.5px;
                    background: transparent;
                }}
                QPlainTextEdit#DocPlainEditor {{
                    background-color: {bg_editor};
                    color: {fg};
                    border: 1px solid {bd};
                    border-radius: 10px;
                    padding: 8px;
                }}
                QFrame#DocEditFooter {{
                    background-color: {bg_hdr};
                    border-top: 1px solid {bd};
                }}
                QLabel#DocEditStatusPill {{
                    background-color: {pill_bg};
                    color: {pill_fg};
                    border: 1px solid {pill_bd};
                    border-radius: 10px;
                    padding: 3px 9px;
                    font-size: 11.5px;
                    font-weight: 600;
                }}
                QPushButton#DocEditCopyBtn, QPushButton#DocEditCancelBtn {{
                    background-color: {btn_bg};
                    color: {btn_fg};
                    border: 1px solid {btn_bd};
                    border-radius: 6px;
                    padding: 5px 12px;
                    font-size: 12px;
                    font-weight: 600;
                }}
                QPushButton#DocEditCopyBtn:hover, QPushButton#DocEditCancelBtn:hover {{
                    background-color: {btn_hover};
                }}
                QPushButton#DocEditSaveBtn {{
                    background-color: #2563EB;
                    color: #FFFFFF;
                    border: 1px solid #1D4ED8;
                    border-radius: 6px;
                    padding: 5px 14px;
                    font-size: 12px;
                    font-weight: 700;
                }}
                QPushButton#DocEditSaveBtn:hover {{
                    background-color: #1D4ED8;
                }}
                QPushButton#DocEditSaveBtn:disabled {{
                    background-color: {bg_base};
                    color: {fg_muted};
                    border-color: {bd};
                }}
                """
            )

        def _is_html_doc(self, doc):
            return doc is not None and doc.kind in {".html", ".htm", ".xhtml"}

        def _toggle_cell_detail_expanded(self, expanded):
            if expanded:
                self.structured_scroll.hide()
                self.cell_detail_expand_btn.setText("목록 함께 보기")
            else:
                self.structured_scroll.show()
                self.cell_detail_expand_btn.setText("상세창 확대")
                total_h = max(480, self.structured_splitter.height())
                self.structured_splitter.setSizes([int(total_h * 0.55), int(total_h * 0.45)])

        def _reset_cell_detail(self, show_panel=False):
            self._active_cell_table = None
            self._active_cell_item = None
            self._active_cell_meta = None
            if hasattr(self, "cell_detail_expand_btn"):
                with QSignalBlocker(self.cell_detail_expand_btn):
                    self.cell_detail_expand_btn.setChecked(False)
                    self.cell_detail_expand_btn.setText("상세창 확대")
            self.structured_scroll.show()
            with QSignalBlocker(self.cell_detail_editor):
                self.cell_detail_editor.clear()
                self.cell_detail_editor.setEnabled(False)
            self.cell_detail_title.setText("선택한 셀 상세 편집")
            self.cell_detail_hint.setText("표의 셀을 클릭하면 전체 내용을 줄 단위로 넓게 수정할 수 있습니다.")
            self.cell_detail_hint.setStyleSheet("font-size: 11px; color: #64748B;")
            self.cell_detail_panel.setVisible(bool(show_panel))
            if show_panel:
                self.structured_splitter.setSizes([260, 220])

        def _clear_structured(self):
            self._reset_cell_detail(show_panel=False)
            while self.structured_layout.count():
                item = self.structured_layout.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.hide()
                    w.deleteLater()

        def _on_mode_tab_changed(self, tab_index):
            if self.document is None:
                return
            if tab_index == 0:
                self.refresh_structured_views()

        def _on_page_changed(self, page_num):
            if self.document is not None and self.document.kind == ".pptx":
                self._active_slide = int(page_num)
                if self.mode_tabs.currentIndex() == 0:
                    self._build_office_structured_view(self._active_slide)

        def refresh_structured_views(self):
            doc = self.document
            if doc is None:
                return
            if doc.kind in OFFICE_EXTENSIONS:
                self._build_office_structured_view(self._active_slide if doc.kind == ".pptx" else None)
            elif self._is_html_doc(doc):
                self._build_html_structured_view()

        def _configure_smart_table(self, tbl, max_r, max_c):
            tbl.setWordWrap(True)
            tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
            tbl.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            tbl.setAlternatingRowColors(True)
            hdr = tbl.horizontalHeader()
            hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            hdr.setStretchLastSection(False)
            tbl.verticalHeader().setDefaultSectionSize(30)

            # Weight column widths proportionally to content length so wide text columns breathe.
            weights = []
            for c in range(max_c):
                longest = 4
                for r in range(max_r):
                    it = tbl.item(r, c)
                    if it is not None:
                        flat_len = len(it.text().replace("\n", " "))
                        longest = max(longest, flat_len)
                weights.append(max(1.0, min(28.0, longest ** 0.65)))
            total_w = sum(weights) or 1.0
            avail_w = max(460, self.width() - 56)
            for c, wt in enumerate(weights):
                col_w = max(56, min(int(avail_w * wt / total_w), max(180, int(avail_w * 0.6))))
                tbl.setColumnWidth(c, col_w)

            tbl.resizeRowsToContents()
            total_h = 0
            for r in range(max_r):
                h = max(30, min(112, tbl.rowHeight(r) + 6))
                tbl.setRowHeight(r, h)
                total_h += h
            tbl.setMinimumHeight(min(320, max(120, total_h + 36)))

        def _select_table_cell(self, tbl, row, col):
            if tbl is None or row < 0 or col < 0:
                return
            item = tbl.item(row, col)
            if item is None:
                return
            meta = item.data(Qt.ItemDataRole.UserRole)
            if not isinstance(meta, dict):
                return
            self._active_cell_table = tbl
            self._active_cell_item = item
            self._active_cell_meta = meta
            col_suffix = f" · {meta['col_header']}" if meta.get("col_header") else ""
            if meta.get("kind") == "office":
                paras = meta["paras"]
                para_texts = [
                    "".join(self._changes.get(i, self.document.segments[i].text) for i in p_runs)
                    for p_runs in paras
                ]
                full_text = "\n".join(para_texts)
                self.cell_detail_title.setText(
                    f"선택한 셀 · {meta['table_label']} ({row + 1}행 {col + 1}열{col_suffix}) — {len(paras)}개 문단"
                )
                self.cell_detail_hint.setText(f"문단 {len(paras)}개 1:1 매핑 · 각 문단 서식 보존 (Tab은 공백으로 변환)")
                self.cell_detail_hint.setStyleSheet("font-size: 11px; color: #64748B;")
            else:
                spans = meta.get("spans", [])
                full_text = item.text()
                self.cell_detail_title.setText(
                    f"선택한 셀 · {meta['table_label']} ({row + 1}행 {col + 1}열{col_suffix}) — {len(spans)}개 블록"
                )
                self.cell_detail_hint.setText("CSS·스크립트와 기존 태그 속성을 보존하며 수정합니다.")
                self.cell_detail_hint.setStyleSheet("font-size: 11px; color: #64748B;")
            with QSignalBlocker(self.cell_detail_editor):
                self.cell_detail_editor.setEnabled(True)
                self.cell_detail_editor.setPlainText(full_text)
            self.cell_detail_panel.show()

        def _apply_office_cell_text(self, meta, raw_text, tbl=None, item=None):
            if self.document is None:
                return
            paras = meta["paras"]
            n = len(paras)
            if not n:
                return
            cleaned = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
            lines = cleaned.split("\n")
            overflow = max(0, len(lines) - n)
            if overflow:
                merged = lines[: n - 1] + [" ".join(lines[n - 1 :])]
                self.cell_detail_hint.setText(
                    f"기존 문단 수({n}줄)를 초과한 {overflow}줄은 마지막 문단에 공백으로 이어 저장됩니다."
                )
                self.cell_detail_hint.setStyleSheet("font-size: 11px; color: #D97706; font-weight: 600;")
            else:
                merged = lines + [""] * (n - len(lines))
                self.cell_detail_hint.setText(f"문단 {n}개 1:1 매핑 · 각 문단 서식 보존 (Tab은 공백으로 변환)")
                self.cell_detail_hint.setStyleSheet("font-size: 11px; color: #64748B;")

            touched = set()
            for k, p_runs in enumerate(paras):
                val = merged[k]
                orig_para = "".join(self.document.segments[i].text for i in p_runs)
                if val == orig_para:
                    for idx in p_runs:
                        self._changes.pop(idx, None)
                        touched.add(idx)
                else:
                    primary = p_runs[0]
                    if val == self.document.segments[primary].text:
                        self._changes.pop(primary, None)
                    else:
                        self._changes[primary] = val
                    touched.add(primary)
                    for extra in p_runs[1:]:
                        if "" == self.document.segments[extra].text:
                            self._changes.pop(extra, None)
                        else:
                            self._changes[extra] = ""
                        touched.add(extra)

            display_text = "\n".join(merged)
            if tbl is not None and item is not None:
                prev_sync = self._syncing_structured
                self._syncing_structured = True
                try:
                    with QSignalBlocker(tbl):
                        item.setText(display_text)
                    row = item.row()
                    tbl.resizeRowToContents(row)
                    tbl.setRowHeight(row, max(30, min(112, tbl.rowHeight(row) + 6)))
                finally:
                    self._syncing_structured = prev_sync

            cur_i = self.selector.currentIndex()
            if cur_i in touched:
                with QSignalBlocker(self.editor):
                    self.editor.setPlainText(self._changes.get(cur_i, self.document.segments[cur_i].text))
            self._status()

        def _on_cell_detail_changed(self):
            if self._syncing_structured or self._active_cell_meta is None:
                return
            meta = self._active_cell_meta
            tbl = self._active_cell_table
            item = self._active_cell_item
            raw_text = self.cell_detail_editor.toPlainText()
            if meta.get("kind") == "office":
                self._apply_office_cell_text(meta, raw_text, tbl=tbl, item=item)
            elif meta.get("kind") == "html":
                self._apply_html_cell_text(meta, raw_text, tbl=tbl, item=item)

        def _build_office_structured_view(self, slide_num=None):
            doc = self.document
            if doc is None or doc.kind not in OFFICE_EXTENSIONS:
                return
            self._syncing_structured = True
            self._clear_structured()
            first_table_pick = None
            try:
                if doc.kind == ".pptx":
                    indices = [i for i, n in enumerate(doc.segments) if n.slide == slide_num]
                    header_txt = f"슬라이드 {slide_num} · 전체 문단 및 표 편집 ({len(indices)}개 구간)"
                    empty_txt = "이 슬라이드에 편집 가능한 텍스트가 없습니다."
                else:
                    indices = list(range(len(doc.segments)))
                    header_txt = f"문서 전체 문단 및 표 편집 ({len(indices)}개 구간)"
                    empty_txt = "이 문서에 편집 가능한 텍스트가 없습니다."
                header = QLabel(header_txt)
                header.setStyleSheet("font-weight: 700; font-size: 12.5px;")
                self.structured_layout.addWidget(header)
                if not indices:
                    self.structured_layout.addWidget(QLabel(empty_txt))
                    self.structured_layout.addStretch()
                    return

                # Preserve paragraph boundaries inside every cell: {(r, c): {(part, para_idx): [seg_idx, ...]}}
                para_groups = {}
                tables = {}
                order = []
                for idx in indices:
                    node = doc.segments[idx]
                    if node.table_idx > 0:
                        tkey = (node.part, node.table_idx)
                        if tkey not in tables:
                            tables[tkey] = {}
                            order.append(("table", tkey))
                        cell_dict = tables[tkey].setdefault((node.row_idx, node.col_idx), {})
                        cell_dict.setdefault((node.part, node.para_idx), []).append(idx)
                    else:
                        pkey = (node.part, node.para_idx)
                        if pkey not in para_groups:
                            para_groups[pkey] = []
                            order.append(("para", pkey))
                        para_groups[pkey].append(idx)

                table_counter = 0
                for kind, key in order:
                    if kind == "para":
                        seg_list = para_groups[key]
                        combined = "".join(self._changes.get(i, doc.segments[i].text) for i in seg_list)
                        lbl = QLabel(f"문단 {key[1]}")
                        lbl.setStyleSheet("font-weight: 600; font-size: 11.5px; opacity: 0.85;")
                        self.structured_layout.addWidget(lbl)
                        box = QLineEdit(combined)
                        box.setPlaceholderText("(빈 문단)")
                        box.textEdited.connect(lambda val, sl=seg_list: self._apply_pptx_group_edit(sl, val))
                        self.structured_layout.addWidget(box)
                    else:
                        table_counter += 1
                        table_label = f"표 {table_counter}"
                        cell_map = tables[key]
                        max_r = max((rc[0] for rc in cell_map), default=0) + 1
                        max_c = max((rc[1] for rc in cell_map), default=0) + 1
                        lbl = QLabel(f"{table_label} ({max_r}행 × {max_c}열) · 셀 클릭 시 아래 상세창에서 편집")
                        lbl.setStyleSheet("font-weight: 700; font-size: 12px; margin-top: 6px;")
                        self.structured_layout.addWidget(lbl)
                        tbl = QTableWidget(max_r, max_c)
                        col_headers = {}
                        for c in range(max_c):
                            h_paras = cell_map.get((0, c))
                            if h_paras:
                                h_txt = " ".join(
                                    "".join(self._changes.get(i, doc.segments[i].text) for i in pr)
                                    for pr in h_paras.values()
                                ).strip()
                                if h_txt and len(h_txt) <= 20:
                                    col_headers[c] = h_txt

                        for (r, c), p_dict in cell_map.items():
                            para_lists = list(p_dict.values())
                            display_val = "\n".join(
                                "".join(self._changes.get(i, doc.segments[i].text) for i in pr)
                                for pr in para_lists
                            )
                            item = QTableWidgetItem(display_val)
                            item.setToolTip(display_val)
                            item.setData(Qt.ItemDataRole.UserRole, {
                                "kind": "office",
                                "table_label": table_label,
                                "col_header": col_headers.get(c, ""),
                                "row": r,
                                "col": c,
                                "paras": para_lists,
                            })
                            tbl.setItem(r, c, item)
                        for r in range(max_r):
                            for c in range(max_c):
                                if tbl.item(r, c) is None:
                                    empty = QTableWidgetItem("")
                                    empty.setFlags(Qt.ItemFlag.ItemIsEnabled)
                                    tbl.setItem(r, c, empty)

                        self._configure_smart_table(tbl, max_r, max_c)
                        tbl.itemChanged.connect(self._on_pptx_table_cell_changed)
                        tbl.currentCellChanged.connect(lambda r, c, _pr, _pc, t=tbl: self._select_table_cell(t, r, c))
                        tbl.cellClicked.connect(lambda r, c, t=tbl: self._select_table_cell(t, r, c))
                        tbl.cellDoubleClicked.connect(
                            lambda r, c, t=tbl: (self._select_table_cell(t, r, c), self.cell_detail_editor.setFocus())
                        )
                        self.structured_layout.addWidget(tbl)

                        if first_table_pick is None:
                            pick_row = 1 if max_r > 1 else 0
                            best_col = 0
                            best_len = -1
                            for c in range(max_c):
                                it = tbl.item(pick_row, c)
                                if it is not None and isinstance(it.data(Qt.ItemDataRole.UserRole), dict):
                                    if len(it.text()) > best_len:
                                        best_len = len(it.text())
                                        best_col = c
                            if best_len >= 0:
                                first_table_pick = (tbl, pick_row, best_col)

                self.structured_layout.addStretch()
                if first_table_pick is not None:
                    self._reset_cell_detail(show_panel=True)
                    tbl0, r0, c0 = first_table_pick
                    with QSignalBlocker(tbl0):
                        tbl0.setCurrentCell(r0, c0)
                    self._select_table_cell(tbl0, r0, c0)
            finally:
                self._syncing_structured = False

        def _apply_pptx_group_edit(self, seg_indices, new_text):
            if self._syncing_structured or self.document is None or not seg_indices:
                return
            # Preserve first run's <rPr> formatting; clear trailing split runs in same paragraph/cell.
            primary = seg_indices[0]
            if new_text == self.document.segments[primary].text:
                self._changes.pop(primary, None)
            else:
                self._changes[primary] = new_text
            for extra in seg_indices[1:]:
                if "" == self.document.segments[extra].text:
                    self._changes.pop(extra, None)
                else:
                    self._changes[extra] = ""
            if self.selector.currentIndex() in seg_indices:
                cur_i = self.selector.currentIndex()
                with QSignalBlocker(self.editor):
                    self.editor.setPlainText(self._changes.get(cur_i, self.document.segments[cur_i].text))
            self._status()

        def _on_pptx_table_cell_changed(self, item):
            if self._syncing_structured:
                return
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and data.get("kind") == "office":
                self._apply_office_cell_text(data, item.text(), tbl=item.tableWidget(), item=item)
                if item is self._active_cell_item:
                    with QSignalBlocker(self.cell_detail_editor):
                        self.cell_detail_editor.setPlainText(item.text())
            elif isinstance(data, list) and data:
                self._apply_pptx_group_edit(data, item.text())

        def _build_html_structured_view(self):
            doc = self.document
            if doc is None or not self._is_html_doc(doc):
                return
            from pyquaddir_html_edit import HtmlEditableModel
            current_html = self._changes.get(0, doc.segments[0].text)
            self._html_model = HtmlEditableModel(current_html)
            self._html_edits = {}
            self._syncing_structured = True
            self._clear_structured()
            first_table_pick = None
            try:
                note = QLabel(
                    f"문구·표 편집 ({len(self._html_model.non_table_blocks)}개 문단 · "
                    f"{len(self._html_model.tables)}개 표) · CSS/스크립트·들여쓰기 보존"
                )
                note.setWordWrap(True)
                note.setStyleSheet("font-weight: 700; font-size: 12px;")
                self.structured_layout.addWidget(note)

                for blk in self._html_model.non_table_blocks[:160]:
                    row_lbl = QLabel(f"{blk.label}  <{blk.tag}>")
                    row_lbl.setStyleSheet("font-size: 11px; font-weight: 600; opacity: 0.8;")
                    self.structured_layout.addWidget(row_lbl)
                    if len(blk.text) > 70 or "\n" in blk.text:
                        ed = QPlainTextEdit(blk.text)
                        ed.setFixedHeight(min(96, max(48, 22 * (blk.text.count("\n") + 2))))
                        ed.textChanged.connect(
                            lambda b=blk, w=ed: self._apply_html_span_edit((b.start, b.end), w.toPlainText(), b.text)
                        )
                        self.structured_layout.addWidget(ed)
                    else:
                        le = QLineEdit(blk.text)
                        le.textEdited.connect(
                            lambda val, b=blk: self._apply_html_span_edit((b.start, b.end), val, b.text)
                        )
                        self.structured_layout.addWidget(le)

                for tbl_data in self._html_model.tables[:20]:
                    if not tbl_data.rows or not tbl_data.col_count:
                        continue
                    t_lbl = QLabel(f"{tbl_data.label} ({len(tbl_data.rows)}행 × {tbl_data.col_count}열) · 셀 클릭 시 아래 상세창에서 편집")
                    t_lbl.setStyleSheet("font-weight: 700; font-size: 12px; margin-top: 6px;")
                    self.structured_layout.addWidget(t_lbl)
                    tbl = QTableWidget(len(tbl_data.rows), tbl_data.col_count)
                    col_headers = {}
                    for c_i, h_cell in enumerate(tbl_data.rows[0]):
                        h_txt = h_cell.text.strip()
                        if h_txt and len(h_txt) <= 20:
                            col_headers[c_i] = h_txt
                    for r_i, row_cells in enumerate(tbl_data.rows):
                        for c_i, cell in enumerate(row_cells):
                            item = QTableWidgetItem("\n".join(b.text for b in cell.blocks) if len(cell.blocks) > 1 else cell.text)
                            item.setToolTip(item.text())
                            if cell.blocks:
                                spans = [(b.start, b.end, b.text) for b in cell.blocks]
                                item.setData(Qt.ItemDataRole.UserRole, {
                                    "kind": "html",
                                    "table_label": tbl_data.label,
                                    "col_header": col_headers.get(c_i, ""),
                                    "row": r_i,
                                    "col": c_i,
                                    "spans": spans,
                                })
                            else:
                                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                            tbl.setItem(r_i, c_i, item)
                    self._configure_smart_table(tbl, len(tbl_data.rows), tbl_data.col_count)
                    tbl.itemChanged.connect(self._on_html_table_cell_changed)
                    tbl.currentCellChanged.connect(lambda r, c, _pr, _pc, t=tbl: self._select_table_cell(t, r, c))
                    tbl.cellClicked.connect(lambda r, c, t=tbl: self._select_table_cell(t, r, c))
                    tbl.cellDoubleClicked.connect(
                        lambda r, c, t=tbl: (self._select_table_cell(t, r, c), self.cell_detail_editor.setFocus())
                    )
                    self.structured_layout.addWidget(tbl)
                    if first_table_pick is None:
                        pick_row = 1 if len(tbl_data.rows) > 1 else 0
                        it_pick = tbl.item(pick_row, 0)
                        if it_pick is not None and isinstance(it_pick.data(Qt.ItemDataRole.UserRole), dict):
                            first_table_pick = (tbl, pick_row, 0)

                self.structured_layout.addStretch()
                if first_table_pick is not None:
                    self._reset_cell_detail(show_panel=True)
                    tbl0, r0, c0 = first_table_pick
                    with QSignalBlocker(tbl0):
                        tbl0.setCurrentCell(r0, c0)
                    self._select_table_cell(tbl0, r0, c0)
            finally:
                self._syncing_structured = False

        def _apply_html_span_edit(self, span, new_text, orig_text):
            if self._syncing_structured or self.document is None or self._html_model is None:
                return
            from pyquaddir_html_edit import HtmlEditableModel
            if new_text == orig_text:
                self._html_edits.pop(span, None)
            else:
                self._html_edits[span] = new_text
            updated = HtmlEditableModel.apply_edits(self._html_model.source, self._html_edits)
            if updated == self.document.segments[0].text:
                self._changes.pop(0, None)
            else:
                self._changes[0] = updated
            with QSignalBlocker(self.editor):
                self.editor.setPlainText(updated)
            self._status()
            if hasattr(self._host, "preview_draft"):
                self._host.preview_draft()

        def _apply_html_cell_text(self, meta, raw_text, tbl=None, item=None):
            spans = meta.get("spans", [])
            if not spans:
                return
            lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            if len(spans) == 1:
                s0, e0, o0 = spans[0]
                self._apply_html_span_edit((s0, e0), " ".join(lines), o0)
            else:
                merged = lines[: len(spans) - 1] + [" ".join(lines[len(spans) - 1 :])] if len(lines) > len(spans) else lines + [""] * (len(spans) - len(lines))
                for (s, e, o), val in zip(spans, merged):
                    self._apply_html_span_edit((s, e), val, o)
            if tbl is not None and item is not None:
                prev_sync = self._syncing_structured
                self._syncing_structured = True
                try:
                    with QSignalBlocker(tbl):
                        item.setText(raw_text)
                    row = item.row()
                    tbl.resizeRowToContents(row)
                    tbl.setRowHeight(row, max(30, min(112, tbl.rowHeight(row) + 6)))
                finally:
                    self._syncing_structured = prev_sync

        def _on_html_table_cell_changed(self, item):
            if self._syncing_structured:
                return
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict) and data.get("kind") == "html":
                self._apply_html_cell_text(data, item.text(), tbl=item.tableWidget(), item=item)
                if item is self._active_cell_item:
                    with QSignalBlocker(self.cell_detail_editor):
                        self.cell_detail_editor.setPlainText(item.text())
            elif data:
                start0, end0, orig0 = data[0]
                self._apply_html_span_edit((start0, end0), item.text(), orig0)
                for s, e, o in data[1:]:
                    self._apply_html_span_edit((s, e), "", o)

        def set_target(self, path, preview=True):
            """Remember the latest selection. True means the draft owns the preview."""
            self.target_path = os.fspath(path) if path else ""
            self._preview = preview
            self.edit_button.setVisible(self.document is None and preview and supports_edit(self.target_path))
            return self.document is not None

        def begin_edit(self):
            if self.document is not None or not self.target_path:
                return
            try:
                doc = EditableDocument(self.target_path)
                if not doc.segments:
                    raise DocumentEditError("편집할 일반 본문 텍스트가 없습니다. 전용 편집기로 여세요.")
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, expat.ExpatError) as exc:
                QMessageBox.warning(self, "본문 편집", str(exc))
                return
            self.document = doc
            if hasattr(self._host, "split_view"):
                self._host.split_view.show()
            self._changes.clear()
            self._html_edits.clear()
            if hasattr(self._host, "_inspect_seq"):
                self._host._inspect_seq += 1
            for attr in ("img_label", "html_browser", "excel_table", "text_preview", "meta_label",
                         "name_heading", "btn_copy_path", "btn_diff_mode", "btn_native_edit", "btn_hwp_copy"):
                widget = getattr(self._host, attr, None)
                if widget is not None and not widget.isHidden():
                    self._hidden_siblings.append(widget)
                    widget.hide()
            self.file_label.setText(f"편집 중 · {doc.path.name}")
            self.file_label.setToolTip(str(doc.path))
            is_office = doc.kind in OFFICE_EXTENSIONS
            is_html = self._is_html_doc(doc)
            self.scope_label.setText("기존 문단과 표 셀의 텍스트를 수정합니다."
                                     if is_office else f"{doc.encoding.upper()} · 기존 줄바꿈 유지")
            if doc.thumbnails:
                self.scope_label.setText(self.scope_label.text() + "\n저장하면 기존 표지 미리보기 그림을 제거합니다.")
            if doc.kind == ".pptx":
                self.scope_label.setText("슬라이드 전체 문단과 표를 한눈에 수정합니다. 표 셀을 클릭하면 아래 상세 편집창에서 전체 내용을 편집할 수 있습니다.")
            elif doc.kind in {".hwpx", ".docx"}:
                self.scope_label.setText("문서 전체 문단과 표를 한눈에 수정합니다. 표 셀을 클릭하면 아래 상세 편집창에서 전체 내용을 편집할 수 있습니다.")
            elif is_html:
                self.scope_label.setText("문구·표 편집 시 CSS와 스크립트는 원본 그대로 유지됩니다.")
            self.selector.setVisible(is_office)
            with QSignalBlocker(self.selector):
                self.selector.clear()
                for node in doc.segments:
                    snippet = node.text[:36] if is_office else ""
                    self.selector.addItem(f"{node.label}   {snippet}".rstrip())
                    if is_office:
                        self.selector.setItemData(self.selector.count() - 1, node.label + "\n" + node.text[:256],
                                                  Qt.ItemDataRole.ToolTipRole)
            view = getattr(self._host, "rich", None)
            selected = 0
            if view and doc.kind == ".pptx":
                self._active_slide = view.page.value()
                prefix = f"슬라이드 {self._active_slide} · "
                selected = next((i for i, item in enumerate(doc.segments) if item.label.startswith(prefix)), 0)
                if self._connected_page_spin is not view.page:
                    if self._connected_page_spin is not None:
                        try:
                            self._connected_page_spin.valueChanged.disconnect(self._on_page_changed)
                        except Exception:
                            pass
                    view.page.valueChanged.connect(self._on_page_changed)
                    self._connected_page_spin = view.page
            self.selector.setCurrentIndex(selected)
            self._select(selected)

            if doc.kind == ".pptx":
                self.mode_tabs.setTabText(0, "슬라이드 전체 편집")
                self.mode_tabs.setTabText(1, "단일 항목 보기")
                self.mode_tabs.setTabVisible(0, True)
                self.mode_tabs.tabBar().setVisible(True)
                self.mode_tabs.setCurrentIndex(0)
                self._build_office_structured_view(self._active_slide)
            elif doc.kind in {".hwpx", ".docx"}:
                self.mode_tabs.setTabText(0, "문서 전체 편집")
                self.mode_tabs.setTabText(1, "단일 항목 보기")
                self.mode_tabs.setTabVisible(0, True)
                self.mode_tabs.tabBar().setVisible(True)
                self.mode_tabs.setCurrentIndex(0)
                self._build_office_structured_view(None)
            elif is_html:
                self.mode_tabs.setTabText(0, "문구·표 편집")
                self.mode_tabs.setTabText(1, "HTML 코드")
                self.mode_tabs.setTabVisible(0, True)
                self.mode_tabs.tabBar().setVisible(True)
                self.mode_tabs.setCurrentIndex(0)
                self._build_html_structured_view()
            else:
                self.mode_tabs.setTabVisible(0, False)
                self.mode_tabs.tabBar().setVisible(False)
                self.mode_tabs.setCurrentIndex(1)

            self._status()
            self._ensure_editor_styled()
            self.apply_theme(bool(getattr(getattr(self._host, "main_window", None), "dark_mode", False)))
            if view and getattr(view, "md_widget", None) is not None and doc.kind in {".md", ".markdown"}:
                view.md_widget.set_external_edit_mode(True)
            self.edit_button.hide()
            self.show()
            if self.mode_tabs.currentIndex() == 1:
                self.editor.setFocus()
            if view:
                self._host.split_view.setSizes([540, 560])

        def _select(self, index):
            if self.document is None or index < 0:
                return
            self.selector.setToolTip(self.document.segments[index].label)
            view = getattr(self._host, "rich", None)
            if view and self.document.kind == ".pptx":
                slide = self.document.segments[index].slide or int(self.document.segments[index].label.split()[1])
                self._active_slide = slide
                if slide != view.page.value():
                    view.page.setValue(slide)
            with QSignalBlocker(self.editor):
                self.editor.setPlainText(self._changes.get(index, self.document.segments[index].text))

        def _capture(self):
            if self.document is None:
                return
            index = self.selector.currentIndex()
            value = self.editor.document().toRawText().replace("\u2029", "\n")
            if value == self.document.segments[index].text:
                self._changes.pop(index, None)
            else:
                self._changes[index] = value
            self._status()

        def _status(self):
            self.save_button.setEnabled(bool(self._changes))
            count = len(self._changes)
            self.status_label.setText(f"저장하지 않은 변경 사항이 있습니다 ({count}개 구간)." if count else "")
            self.status_label.setVisible(bool(count))

        def save_copy(self):
            from PyQt6.QtWidgets import QFileDialog
            doc = self.document
            if not doc:
                return
            out, _ = QFileDialog.getSaveFileName(self, "새 사본 저장", str(doc.path.with_stem(doc.path.stem + "_수정")))
            if not out:
                return
            try:
                if Path(out).suffix.lower() != doc.path.suffix.lower():
                    raise ValueError("같은 확장자로 저장하세요.")
                doc._check_source()
                data = doc._encoded(self._changes) if self._changes else doc.original
                with open(out, "xb") as stream:
                    stream.write(data)
                self._finish()
                self.saved.emit(out)
                return
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
                self.status_label.setText(f"사본을 저장하지 못했습니다. {exc}")
            self.status_label.show()

        def save_document(self):
            """Keep both the current selection and its draft if the save fails."""
            if self.document is None:
                return True
            path = str(self.document.path)
            try:
                changed = self.document.save(self._changes)
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, expat.ExpatError) as exc:
                self.status_label.setText(f"저장하지 못했습니다. {exc}")
                self.status_label.show()
                return False
            self._finish()
            if changed:
                self.saved.emit(path)
            return True

        def request_leave(self):
            if self.document is None:
                return True
            if self._changes:
                prompt = QMessageBox(self)
                prompt.setWindowTitle("본문 편집")
                prompt.setText(f"‘{self.document.path.name}’의 변경 사항을 저장할까요?")
                save = prompt.addButton("저장", QMessageBox.ButtonRole.AcceptRole)
                discard = prompt.addButton("저장 안 함", QMessageBox.ButtonRole.DestructiveRole)
                cancel = prompt.addButton("계속 편집", QMessageBox.ButtonRole.RejectRole)
                prompt.setDefaultButton(cancel)
                prompt.setEscapeButton(cancel)
                prompt.exec()
                if prompt.clickedButton() == save:
                    return self.save_document()
                if prompt.clickedButton() != discard:
                    return False
            self._finish()
            return True

        def _finish(self):
            if self._connected_page_spin is not None:
                try:
                    self._connected_page_spin.valueChanged.disconnect(self._on_page_changed)
                except Exception:
                    pass
                self._connected_page_spin = None
            self.document = None
            view = getattr(self._host, "rich", None)
            if view and getattr(view, "md_widget", None) is not None:
                view.md_widget.set_external_edit_mode(False)
            self._changes.clear()
            self._html_edits.clear()
            self._html_model = None
            self._clear_structured()
            self.hide()
            for widget in self._hidden_siblings:
                widget.show()
            self._hidden_siblings.clear()
            self.set_target(self.target_path, self._preview)
            self._on_finished()

    globals()[name] = DocumentEditPane
    return DocumentEditPane
