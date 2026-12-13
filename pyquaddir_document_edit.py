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
    outer_paragraphs = 0
    paragraph_count = cell_count = depth = 0
    text_depth = None
    pending = None
    section = "" if word or presentation else f"구역 {int(_SECTION.fullmatch(part)[1]) + 1} · "

    def start(name, attrs):
        nonlocal depth, paragraph_count, cell_count, pending, text_depth, outer_paragraphs
        depth += 1
        if pending:
            pending["mixed"] = True
        ns, _, tag = name.rpartition(" ")
        if ns not in namespaces:
            return
        if tag == "tbl":
            rows.append(0)
        if tag == "tr" and rows:
            if rows[-1]:
                layout.write("\n")
            rows[-1] += 1
        if tag == "tc":
            cell_count += 1
            cells.append(cell_count)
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
            cell = f"표 셀 {cells[-1]} · " if cells else ""
            offset = parser.CurrentByteIndex
            pending = dict(depth=depth, start=offset, content=_tag_end(data, offset), raw=[],
                           layout_offset=layout_base + layout.tell(),
                           mixed=False, label=f"{section}{cell}문단 {para} · 텍스트 {run}")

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
                                         part, a, b, end_offset, tag_name, pending["layout_offset"]))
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
                    nodes = [replace(node, label=f"슬라이드 {number} · {node.label}") for node in nodes]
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
    from PyQt6.QtGui import QKeySequence, QShortcut
    from PyQt6.QtWidgets import (
        QComboBox, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
        QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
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

            self.edit_button = QToolButton(parent)
            self.edit_button.setText("본문 편집")
            self.edit_button.setToolTip("선택한 파일을 미리 보기 창에서 편집")
            self.edit_button.clicked.connect(self.begin_edit)
            self.edit_button.hide()

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            self.file_label = QLabel()
            self.file_label.setWordWrap(True)
            self.file_label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(self.file_label)
            self.scope_label = QLabel()
            self.scope_label.setWordWrap(True)
            layout.addWidget(self.scope_label)
            self.selector = QComboBox()
            self.selector.setAccessibleName("수정할 문단과 텍스트")
            self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.selector.setMinimumContentsLength(10)
            self.selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.selector.currentIndexChanged.connect(self._select)
            layout.addWidget(self.selector)
            self.editor = QPlainTextEdit()
            self.editor.setMinimumWidth(0)
            self.editor.setAccessibleName("선택한 본문 편집")
            self.editor.textChanged.connect(self._capture)
            layout.addWidget(self.editor, 1)
            self.status_label = QLabel()
            self.status_label.setTextFormat(Qt.TextFormat.PlainText)
            self.status_label.setWordWrap(True)
            layout.addWidget(self.status_label)
            actions = QHBoxLayout()
            actions.addStretch()
            self.copy_button = QPushButton("사본 저장")
            self.copy_button.clicked.connect(self.save_copy)
            actions.addWidget(self.copy_button)
            self.cancel_button = QPushButton("닫기")
            self.cancel_button.clicked.connect(self.request_leave)
            actions.addWidget(self.cancel_button)
            self.save_button = QPushButton("저장")
            self.save_button.clicked.connect(self.save_document)
            actions.addWidget(self.save_button)
            layout.addLayout(actions)
            shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.save_document)
            self.hide()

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
            self.scope_label.setText("기존 문단과 표 셀의 텍스트를 한 줄씩 수정합니다."
                                     if is_office else f"{doc.encoding.upper()} · 기존 줄바꿈 유지")
            if doc.thumbnails:
                self.scope_label.setText(self.scope_label.text() + "\n저장하면 기존 표지 미리보기 그림을 제거합니다.")
            if doc.kind == ".pptx":
                self.scope_label.setText("슬라이드에 있는 문구를 수정합니다. 저장 후 줄바꿈을 확인하세요.")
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
                prefix = f"슬라이드 {view.page.value()} · "
                selected = next((i for i, item in enumerate(doc.segments) if item.label.startswith(prefix)), 0)
            self.selector.setCurrentIndex(selected)
            self._select(selected)
            self._status()
            self.edit_button.hide()
            self.show()
            self.editor.setFocus()
            if view:
                self._host.split_view.setSizes([600, 420])

        def _select(self, index):
            if self.document is None or index < 0:
                return
            self.selector.setToolTip(self.document.segments[index].label)
            view = getattr(self._host, "rich", None)
            if view and self.document.kind == ".pptx":
                slide = int(self.document.segments[index].label.split()[1])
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
            self.status_label.setText("저장하지 않은 변경 사항이 있습니다." if self._changes else "")
            self.status_label.setVisible(bool(self._changes))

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
            self.document = None
            self._changes.clear()
            self.hide()
            for widget in self._hidden_siblings:
                widget.show()
            self._hidden_siblings.clear()
            self.set_target(self.target_path, self._preview)
            self._on_finished()

    globals()[name] = DocumentEditPane
    return DocumentEditPane
