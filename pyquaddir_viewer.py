"""Shared document surface for the sidebar and Open in viewer."""
from pathlib import Path
import json

from PyQt6.QtCore import (Qt, QAbstractTableModel, QBuffer, QIODevice, QPointF, QTimer,
                          QSignalBlocker, QModelIndex)
from PyQt6.QtGui import QColor, QFont, QKeySequence, QShortcut, QTextDocument
from PyQt6.QtWidgets import (QAbstractSpinBox, QApplication, QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QComboBox,
    QLineEdit, QLabel, QTextBrowser, QTreeWidget, QTreeWidgetItem, QStackedWidget,
    QTableView, QFileDialog, QInputDialog, QStyledItemDelegate, QSpinBox, QSizePolicy)
from pyquaddir_render import WEB, OFFICE, web_pdf, web_page, office_pdf, slide_outline
from pyquaddir_sheets import letters, workbook, cell_copy


def prepare(path, stop):
    ext = path.suffix.lower()
    if path.stat().st_size > 128 * 1024**2:
        raise ValueError("128 MB를 넘습니다. 연결 앱에서 열어 주세요.")
    raw = path.read_bytes()
    if ext == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("PDF 문서가 아닙니다.")
        return "pdf", raw
    if ext in {".xlsx", ".xlsm"}:
        return "book", (raw, workbook(raw))
    if ext == ".pptx":
        return "pages", (raw, slide_outline(raw))
    if ext == ".hwpx":
        from pyquaddir_render import hwpx_html
        return "hwpx", hwpx_html(raw)
    if ext == ".docx":
        from pyquaddir_document_edit import read_document_preview
        return "pages", (raw, [read_document_preview(path, max_chars=120000)])
    if len(raw) > 4 * 1024**2:
        raise ValueError("4 MB를 넘는 텍스트는 연결 앱에서 열어 주세요.")
    from pyquaddir_document_edit import _decode_text
    return "source", _decode_text(raw)[0]


class StaticText(QTextBrowser):
    def loadResource(self, kind, url):
        # Markdown in a local file should not fetch other files or URLs.
        return None


class PageJumpSpinBox(QSpinBox):
    """Number-only page input without spin arrows or accidental wheel jumps."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setKeyboardTracking(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(56)
        self.setRange(1, 1)
        self.setAccessibleName("쪽 번호")

    def wheelEvent(self, event):
        event.ignore()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if self.lineEdit() is not None:
            self.lineEdit().deselect()


class SheetModel(QAbstractTableModel):
    def __init__(self, sheet, parent):
        super().__init__(parent)
        self.sheet = sheet

    def rowCount(self, parent=None):
        return self.sheet.rows

    def columnCount(self, parent=None):
        return self.sheet.cols

    def headerData(self, section, orientation, role):
        if role == Qt.ItemDataRole.DisplayRole:
            return letters(section+1) if orientation == Qt.Orientation.Horizontal else str(section+1)

    def data(self, index, role):
        cell = self.sheet.cells.get((index.row()+1, index.column()+1))
        if not cell:
            return
        value, style, _, raw = cell
        roles = Qt.ItemDataRole
        if role == roles.DisplayRole:
            return value
        if role == roles.ToolTipRole:
            return raw
        if role == roles.BackgroundRole and style.get("fill"):
            return QColor(style["fill"])
        if role == roles.ForegroundRole and style.get("ink"):
            return QColor(style["ink"])
        if role == roles.FontRole:
            font = QFont(style.get("name") or "Malgun Gothic")
            font.setBold(style.get("bold", False))
            font.setPointSizeF(max(6, min(48, float(style.get("sz") or 10))))
            return font
        if role == roles.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignVCenter | {"center": Qt.AlignmentFlag.AlignHCenter,
                    "right": Qt.AlignmentFlag.AlignRight}.get(style.get("align"), Qt.AlignmentFlag.AlignLeft)


class Borders(QStyledItemDelegate):
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        cell = index.model().sheet.cells.get((index.row()+1, index.column()+1))
        if cell and cell[1].get("edges"):
            painter.save()
            painter.setPen(QColor("#505b6e"))
            r = option.rect
            for name, a, b in [("top", r.topLeft(), r.topRight()), ("bottom", r.bottomLeft(), r.bottomRight()),
                               ("left", r.topLeft(), r.bottomLeft()), ("right", r.topRight(), r.bottomRight())]:
                if name in cell[1]["edges"]:
                    painter.drawLine(a, b)
            painter.restore()


def _tree(tree, obj):
    tree.clear()
    remaining = 10000
    def add(parent, key, value):
        nonlocal remaining
        remaining -= 1
        group = isinstance(value, (list, dict))
        label = f"{len(value)}개" if group else json.dumps(value, ensure_ascii=False)
        item = QTreeWidgetItem(parent, [str(key), label])
        if group:
            for k, v in (value.items() if isinstance(value, dict) else enumerate(value)):
                if remaining <= 0:
                    return
                add(item, k, v)
    add(tree, "JSON", obj)
    tree.expandToDepth(1)
    return remaining <= 0


class DocumentView(QWidget):
    def __init__(self, host, path, prepared):
        super().__init__(host)
        self.host = host
        self.jobs = host.main_window.jobs
        self.path, self.ext = Path(path), Path(path).suffix.lower()
        self.kind, self.data = prepared
        self.doc = self.buffer = self.pdf = self.md_widget = None
        self.companion = getattr(host, "css_companion", None) if self.ext == ".css" else None
        self.pages = []
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.timeout.connect(self.update_web)
        self._pending_md_draft = None
        self._md_draft_timer = QTimer(self)
        self._md_draft_timer.setSingleShot(True)
        self._md_draft_timer.timeout.connect(self._flush_md_draft)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(4)
        self.toolbar = QHBoxLayout()
        self.toolbar.setSpacing(6)
        self.box.addLayout(self.toolbar)
        self.controls = self.row()
        self.nav = self.row()
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(0)
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.box.addWidget(self.stack, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.box.addWidget(self.note)
        self.dark = bool(getattr(host.main_window, "dark_mode", False))
        self.text = StaticText()
        self.text.setOpenLinks(False)
        self.text.setOpenExternalLinks(False)
        self.text.setStyleSheet(
            "background:#1E293B;color:#F8FAFC;border:1px solid #334155;padding:10px;"
            if self.dark else
            "background:white;color:#192536;border:1px solid #ced6e0;padding:10px;"
        )
        self.stack.addWidget(self.text)
        self.page = PageJumpSpinBox()
        self.page_total = QLabel("/ 1")
        self.page_total.setMinimumWidth(36)
        self.page_total.setTextFormat(Qt.TextFormat.PlainText)
        self.page.valueChanged.connect(self._on_page_changed)
        self._page_jump_shortcut = QShortcut(QKeySequence("Ctrl+G"), self)
        self._page_jump_shortcut.activated.connect(self._focus_page_jump)
        self.match = None
        self.initial_page = getattr(host, "last_page", 1)
        if self.kind == "hwpx":
            self.text.setHtml(self.data)
            self.note.setText("한글 문단·표 간략 보기 · 원본 배치는 연결 앱에서 확인하세요.")
        elif self.kind == "book":
            self.make_book()
        elif self.kind == "pdf":
            self.show_pdf(self.data)
        elif self.kind == "pages":
            raw, self.pages = self.data
            self.make_nav()
            self.page.setMaximum(len(self.pages))
            self.page_total.setText(f"/ {len(self.pages)}")
            self.page.setValue(min(self.initial_page, len(self.pages)))
            self.jump(self.page.value())
            if self.ext in OFFICE:
                self.note.setText("간략 보기 · 인쇄 페이지를 준비하는 중…")
                ext = self.ext
                self.convert(lambda stop, emit: office_pdf(raw, ext, stop))
            else:
                self.note.setText("간략 보기 · 한글 문서 본문")
        else:
            if self.ext in WEB:
                if self.ext == ".css":
                    self.button("HTML 선택", self.pick_html, self.controls)
                self.widths = QComboBox()
                self.widths.setMaximumWidth(120)
                self.widths.addItems(["PC 1120", "태블릿 768", "모바일 390"])
                self.widths.currentIndexChanged.connect(self.update_web)
                self.controls.addWidget(self.widths)
            if self.ext == ".json":
                self.tree = QTreeWidget()
                self.tree.setHeaderLabels(["항목", "값"])
                self.tree.setColumnWidth(0, 165)
                self.tree.setAlternatingRowColors(True)
                self.stack.addWidget(self.tree)
            if self.ext in (".md", ".markdown"):
                from pyquaddir_markdown_viewer import MarkdownLiveEditorWidget
                self.md_widget = MarkdownLiveEditorWidget(dark=self.dark, parent=self)
                self.md_widget.saved.connect(self._on_md_saved)
                self.stack.addWidget(self.md_widget)
            self.source = StaticText()
            self.source.setLineWrapMode(QTextBrowser.LineWrapMode.NoWrap)
            self.source.setFont(QFont("Consolas", 10))
            self.stack.addWidget(self.source)
            self.toggle = self.button("원문", self.switch_source, self.controls)
            self.toggle.setCheckable(True)
            if self.ext in (".md", ".markdown") and self.md_widget is not None:
                self.toggle.hide()
                self.note.hide()
                self.box.setSpacing(0)
            self.display(self.data)

    def resizeEvent(self, event):
        from PyQt6.QtWidgets import QBoxLayout
        super().resizeEvent(event)
        horizontal = self.width() >= (760 if self.ext in WEB else 540)
        self.toolbar.setDirection(QBoxLayout.Direction.LeftToRight if horizontal else QBoxLayout.Direction.TopToBottom)
        if self.match is not None:
            self.query.setVisible(self.width() >= 490 or self.ext not in WEB)
            self.search_button.setVisible(self.width() >= 490 or self.ext not in WEB)

    def row(self):
        row = QHBoxLayout()
        row.setSpacing(3)
        row.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.toolbar.addLayout(row)
        return row

    def button(self, title, fn, row):
        btn = QToolButton()
        btn.setText(title)
        btn.clicked.connect(fn)
        row.addWidget(btn)
        return btn

    def stop(self):
        self.jobs.cancel(self, "render")
        self.pending.stop()
        self._md_draft_timer.stop()
        self._pending_md_draft = None

    def convert(self, fn):
        self.jobs.start(self, "render", fn, None, self.show_pdf, self.failed)

    def failed(self, reason):
        self.note.setText(str(reason))
        if self.ext in WEB:
            self.text.setPlainText(str(reason))
            self.stack.setCurrentWidget(self.text)

    def _focus_page_jump(self):
        if self.page.isVisible():
            self.page.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.page.selectAll()

    def _on_page_changed(self, num):
        if self.page.lineEdit() is not None:
            self.page.lineEdit().deselect()
        self.jump(num)

    def make_nav(self):
        if self.page.parent():
            return
        self.button("◀ 이전", lambda: self.page.stepDown(), self.nav)
        self.nav.addWidget(self.page)
        self.nav.addWidget(self.page_total)
        self.button("다음 ▶", lambda: self.page.stepUp(), self.nav)

    def jump(self, num):
        if self.pdf:
            self.pdf.pageNavigator().jump(num - 1, QPointF())
        elif self.pages:
            self.text.setPlainText(self.pages[num-1] or "텍스트가 없는 페이지입니다.")
            self.follow_slide(num)

    def show_pdf(self, raw):
        try:
            from PyQt6.QtPdf import QPdfDocument, QPdfSearchModel
            from PyQt6.QtPdfWidgets import QPdfView
        except ImportError:
            self.failed("Qt PDF 모듈이 없습니다. 연결 앱에서 열어 주세요.")
            return
        doc = QPdfDocument(self)
        buffer = QBuffer(doc)
        buffer.setData(raw)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        doc.load(buffer)
        if not doc.pageCount():
            doc.deleteLater()
            self.failed("암호가 필요하거나 페이지를 읽을 수 없습니다.")
            return
        current = min(self.page.value() if self.pdf or self.ext == ".pptx" else self.initial_page, doc.pageCount())
        if self.pdf is None:
            self.make_nav()
            self.pdf = QPdfView(self.stack)
            self.pdf.setPageMode(QPdfView.PageMode.SinglePage if self.ext == ".pptx" else QPdfView.PageMode.MultiPage)
            backdrop = "#121418" if self.dark else "#687485"
            self.pdf.setStyleSheet(f"QPdfView {{background:{backdrop};border:none;}}")
            self.stack.addWidget(self.pdf)
            self.zoom = QComboBox()
            self.zoom.addItems(["쪽 맞춤", "폭 맞춤", "75%", "100%", "125%", "150%", "200%"])
            self.zoom.setCurrentIndex(0 if self.ext == ".pptx" else 1)
            self.zoom.currentIndexChanged.connect(self.set_zoom)
            self.zoom.setMaximumWidth(92)
            self.nav.addWidget(self.zoom)
            self.pdf.pageNavigator().currentPageChanged.connect(self.moved)
            self.match = QPdfSearchModel(self)
            self.pdf.setSearchModel(self.match)
            self.query = QLineEdit()
            self.query.setPlaceholderText("문서에서 찾기")
            self.query.setClearButtonEnabled(True)
            self.query.setMaximumWidth(200)
            self.query.setMinimumWidth(40)
            self.query.textChanged.connect(self.match.setSearchString)
            self.query.returnPressed.connect(self.next_match)
            self.controls.addWidget(self.query)
            self.search_button = self.button("찾기", self.next_match, self.controls)
            if self.width() < 490 and self.ext in WEB:
                self.query.hide()
                self.search_button.hide()
        old = self.doc
        self.doc, self.buffer = doc, buffer
        self.pdf.setDocument(doc)
        self.match.setDocument(doc)
        if old:
            old.close()
            old.deleteLater()
        self.page.setRange(1, doc.pageCount())
        self.page_total.setText(f"/ {doc.pageCount()}")
        self.set_zoom()
        self.jump(current)
        self.moved(current - 1)
        self.note.setText(self.caption() if self.ext in WEB else
                          "LibreOffice 변환 · 글꼴이나 배치가 다를 수 있습니다." if self.ext in OFFICE else "")
        if not getattr(self, "toggle", None) or not self.toggle.isChecked():
            self.stack.setCurrentWidget(self.pdf)
        # The first layout of a multi-page QPdfView may reset the navigator to page 1.
        if current > 1:
            timer = QTimer(doc)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda: self.jump(current) if self.doc is doc else None)
            timer.start(0)

    def moved(self, index):
        with QSignalBlocker(self.page):
            self.page.setValue(index+1)
        self.follow_slide(index+1)

    def follow_slide(self, number):
        editor = getattr(self.host, "doc_editor", None)
        if self.ext == ".pptx" and editor and editor.document:
            prefix = f"슬라이드 {number} · "
            if not editor.selector.currentText().startswith(prefix):
                row = editor.selector.findText(prefix, Qt.MatchFlag.MatchStartsWith)
                if row >= 0:
                    editor.selector.setCurrentIndex(row)

    def next_match(self):
        count = self.match.rowCount(QModelIndex())
        if count:
            i = (self.pdf.currentSearchResultIndex() + 1) % count
            self.pdf.setCurrentSearchResultIndex(i)
            self.pdf.pageNavigator().jump(self.match.resultAtIndex(i))
            self.note.setText(f"검색 결과 {i+1} / {count}")
        else:
            self.note.setText("검색 결과가 없습니다.")

    def set_zoom(self):
        index = self.zoom.currentIndex()
        mode = self.pdf.ZoomMode
        self.pdf.setZoomMode([mode.FitInView, mode.FitToWidth][index] if index < 2 else mode.Custom)
        if index >= 2:
            self.pdf.setZoomFactor(int(self.zoom.currentText()[:-1]) / 100)

    def find(self, query, forward=True):
        if self.md_widget is not None and self.stack.currentWidget() is self.md_widget:
            return self.md_widget.find_text(query, forward=forward)
        if self.pdf is not None and self.match is not None:
            self.query.setText(query)
            self.next_match()
            return self.match.rowCount(QModelIndex())
        return 0

    def _on_md_saved(self, saved_path):
        if self.md_widget is None:
            return
        text = self.md_widget.current_text()
        self.data = text
        with QSignalBlocker(self.source):
            self.source.setPlainText(text)
        self.text.document().setMarkdown(
            text,
            QTextDocument.MarkdownFeature.MarkdownNoHTML | QTextDocument.MarkdownFeature.MarkdownDialectGitHub,
        )
        self.note.setText(f"저장 완료 · {Path(saved_path).name}")
        self.note.show()
        win = getattr(self.host, "main_window", None)
        if win is not None and getattr(win, "autorefresh", None) is not None:
            win.autorefresh.notify_file_mutated(str(saved_path), str(self.path))

    def switch_source(self, checked):
        if self._md_draft_timer.isActive() and self._pending_md_draft is not None:
            self._md_draft_timer.stop()
            self._flush_md_draft()
        self.toggle.setText("미리 보기" if checked else "원문")
        self.stack.setCurrentWidget(self.source if checked else self.preview_widget())

    def _flush_md_draft(self):
        if self._pending_md_draft is None:
            return
        value = self._pending_md_draft
        self._pending_md_draft = None
        prev_focus = QApplication.focusWidget()
        with QSignalBlocker(self.source):
            self.source.setPlainText(value)
        self.text.document().setMarkdown(
            value,
            QTextDocument.MarkdownFeature.MarkdownNoHTML | QTextDocument.MarkdownFeature.MarkdownDialectGitHub,
        )
        if self.md_widget is not None:
            self.md_widget.load_text(value, path=self.path, mark_clean=False, preserve_scroll=True)
        if prev_focus is not None and QApplication.focusWidget() is not prev_focus:
            try:
                prev_focus.setFocus()
            except RuntimeError:
                pass

    def preview_widget(self):
        if self.ext in (".md", ".markdown") and self.md_widget is not None:
            return self.md_widget
        if self.ext == ".json" and self.tree.topLevelItemCount():
            return self.tree
        return self.pdf or self.text

    def display(self, value, draft=False):
        if draft and self.ext in (".md", ".markdown"):
            self.data = value
            self._pending_md_draft = value
            self._md_draft_timer.start(650)
            return
        self._md_draft_timer.stop()
        self._pending_md_draft = None
        self.data = value
        self.source.setPlainText(value)
        self.note.clear()
        if self.ext in (".md", ".markdown") and self.md_widget is not None:
            self.note.hide()
        if self.ext == ".json":
            try:
                if _tree(self.tree, json.loads(value)):
                    self.note.setText("앞 10,000개 항목을 표시합니다.")
            except (ValueError, RecursionError) as error:
                self.tree.clear()
                self.text.setPlainText(str(error))
        elif self.ext in (".md", ".markdown"):
            self.text.document().setMarkdown(value, QTextDocument.MarkdownFeature.MarkdownNoHTML |
                                  QTextDocument.MarkdownFeature.MarkdownDialectGitHub)
            if self.md_widget is not None:
                loaded_from_disk = False
                if not draft and self.path.is_file():
                    try:
                        from pyquaddir_document_edit import _decode_text
                        disk_text = _decode_text(self.path.read_bytes())[0]
                        if disk_text == value:
                            self.md_widget.load_file(self.path)
                            loaded_from_disk = True
                    except (OSError, UnicodeDecodeError):
                        loaded_from_disk = False
                if not loaded_from_disk:
                    self.md_widget.load_text(value, path=self.path, mark_clean=not draft)
        elif draft:
            self.jobs.cancel(self, "render")
            self.pending.start(650)
        else:
            self.update_web()
        self.switch_source(self.toggle.isChecked())

    def caption(self):
        if self.ext == ".css":
            return "스타일 적용 · " + (self.companion.name if self.companion else "예시 페이지 · HTML을 선택할 수 있습니다.")
        return "인쇄 화면 · 스크립트와 외부 연결 꺼짐"

    def pick_html(self):
        name, _ = QFileDialog.getOpenFileName(self, "스타일을 적용할 HTML", str(self.path.parent),
                                              "HTML (*.html *.htm *.xhtml)")
        if name:
            self.companion = self.host.css_companion = Path(name)
            self.update_web()

    def update_web(self):
        path, value, target = self.path, self.data, self.companion
        width = [1120, 768, 390][self.widths.currentIndex()]
        self.note.setText("페이지를 그리는 중…")
        self.convert(lambda stop, emit: web_pdf(web_page(path, value, target, width), stop))

    def make_book(self):
        self.raw, self.sheets = self.data
        self.grid = QTableView()
        self.grid.setItemDelegate(Borders(self.grid))
        if self.dark:
            self.grid.setStyleSheet(
                "QTableView{background:#0F172A;color:#F8FAFC;gridline-color:#334155;"
                "selection-background-color:#2563EB;selection-color:white;}"
            )
        else:
            self.grid.setStyleSheet(
                "QTableView{background:white;color:#172334;gridline-color:#d6dfe9;"
                "selection-background-color:#176b57;selection-color:white;}"
            )
        self.stack.addWidget(self.grid)
        self.stack.setCurrentWidget(self.grid)
        self.tabs = QComboBox()
        self.tabs.setMinimumContentsLength(5)
        self.tabs.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.tabs.addItems([s.title for s in self.sheets])
        self.tabs.currentIndexChanged.connect(self.load_sheet)
        self.controls.addWidget(self.tabs)
        if self.ext == ".xlsx":
            self.button("셀 수정 사본", self.edit_cell, self.controls)
        self.load_sheet(0)

    def load_sheet(self, index):
        sheet = self.sheets[index]
        grid = self.grid
        old = grid.model()
        grid.clearSpans()
        grid.setModel(SheetModel(sheet, grid))
        if old:
            old.deleteLater()
        for section, sizes, unit, default in ((grid.horizontalHeader(), sheet.widths, 7, 95),
                                               (grid.verticalHeader(), sheet.heights, 1.33, 24)):
            section.setDefaultSectionSize(default)
            for i in range(section.count()):
                size = sizes.get(i+1)
                section.setSectionHidden(i, size == 0)
                section.resizeSection(i, min(1600, int(unit*size)) if size else default)
        for r, c, h, w in sheet.merges:
            if h > 0 and w > 0 and h*w > 1:
                grid.setSpan(r-1, c-1, h, w)
        grid.selectionModel().currentChanged.connect(self.describe_cell)
        grid.setCurrentIndex(grid.model().index(0, 0))
        self.describe_cell(grid.currentIndex())

    def describe_cell(self, index):
        sheet = self.sheets[self.tabs.currentIndex()]
        prefix = "일부 표시 · " if sheet.clipped else ""
        label = letters(index.column()+1) + str(index.row()+1) if index.isValid() else "빈 시트"
        self.note.setText(f"{prefix}{sheet.title}  ·  {label}  ·  수식은 저장된 결과 기준")

    def edit_cell(self):
        sheet = self.sheets[self.tabs.currentIndex()]
        idx = self.grid.currentIndex()
        cell = sheet.cells.get((idx.row()+1, idx.column()+1))
        if not cell or not cell[2]:
            self.note.setText("수식·빈 셀·보호된 셀은 수정할 수 없습니다.")
            return
        value, ok = QInputDialog.getText(self, "셀 수정", f"{sheet.title} · {cell[2]}  (수식 재계산은 Excel에서)", text=cell[3])
        if ok and value != cell[3]:
            name, _ = QFileDialog.getSaveFileName(self, "새 사본 저장", str(self.path.with_stem(self.path.stem + "_수정")),
                                                  "Excel (*.xlsx)")
            if name:
                path, raw = self.path, self.raw
                win = self.host.main_window
                def notify(message):
                    from PyQt6 import sip
                    if not sip.isdeleted(self):
                        self.note.setText(message)
                    win.show_status_message(message)

                def on_saved(_result):
                    notify(f"사본 저장 · {name}")
                    if getattr(win, "autorefresh", None) is not None:
                        win.autorefresh.notify_file_mutated(str(name), str(path))

                self.jobs.start(win, "sheet-save-" + str(id(self)) + name,
                                lambda stop, emit: cell_copy(path, raw, sheet.part, cell[2], value, name),
                                None, on_saved, notify)
