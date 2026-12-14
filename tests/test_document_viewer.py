"""Regressions for the standalone viewer and the shared inspector."""
from io import BytesIO
import os
from pathlib import Path
from threading import Event
from zipfile import ZipFile

import pytest
from pyquaddir_document_edit import EditableDocument
from pyquaddir_render import slide_outline, web_page
from pyquaddir_sheets import workbook, cell_copy


def presentation(path):
    with ZipFile(path, "w") as z:
        z.writestr("ppt/presentation.xml",
                   '<p:presentation xmlns:p="urn:test" xmlns:r="urn:rels"><p:sldIdLst>'
                   '<p:sldId r:id="two"/><p:sldId r:id="one"/></p:sldIdLst></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels",
                   '<Relationships><Relationship Id="one" Target="slides/slide1.xml"/>'
                   '<Relationship Id="two" Target="/ppt/slides/slide2.xml"/></Relationships>')
        for i in range(1, 3):
            z.writestr(f"ppt/slides/slide{i}.xml",
                       '<slide><a:p xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                       f'<a:r><a:rPr b="1"/><a:t>제목 {i}</a:t></a:r></a:p></slide>')
        z.writestr("ppt/media/pic.png", b"unchanged")


def test_presentation_uses_slide_order_and_preserves_other_parts(tmp_path):
    path = tmp_path / "presentation.pptx"
    presentation(path)
    old = path.read_bytes()
    assert slide_outline(old) == ["제목 2", "제목 1"]
    doc = EditableDocument(path)
    assert doc.segments[0].label.startswith("슬라이드 1")
    doc.save({0: "수정 & 확인"})
    assert slide_outline(path.read_bytes()) == ["수정 & 확인", "제목 1"]
    with ZipFile(BytesIO(old)) as a, ZipFile(path) as b:
        for part in a.namelist():
            if part.endswith("slide2.xml"):
                assert a.read(part).replace("제목 2".encode(), "수정 &amp; 확인".encode()) == b.read(part)
            else:
                assert a.read(part) == b.read(part)


def spreadsheet(path):
    with ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns:r="urn:rels"><sheets>'
                   '<sheet name="검토" r:id="two"/><sheet name="원본" r:id="one"/>'
                   '<sheet state="hidden" name="숨김" r:id="hide"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships>'
                   '<Relationship Id="one" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="two" Target="worksheets/sheet2.xml"/>'
                   '<Relationship Id="hide" Target="worksheets/sheet3.xml"/></Relationships>')
        z.writestr("xl/styles.xml", '<styleSheet><fonts><font><b/></font></fonts>'
                   '<fills><fill><patternFill><fgColor rgb="FFDEF4EE"/></patternFill></fill></fills>'
                   '<cellXfs><xf numFmtId="0"/><xf numFmtId="3"/></cellXfs></styleSheet>')
        for i in range(1, 4):
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       '<worksheet><cols><col min="1" max="2" width="21"/></cols><sheetData>'
                       f'<row r="1" ht="28"><c r="A1" t="inlineStr"><is><t>보고 {i}</t></is></c></row>'
                       '<row r="4"><c r="B4" s="1"><v>12345</v></c><c r="C4"><f>B4+1</f><v>12346</v></c></row>'
                       '</sheetData><mergeCells><mergeCell ref="A1:C1"/></mergeCells></worksheet>')


def test_sheet_order_gaps_and_copy(tmp_path):
    path = tmp_path / "order.xlsx"
    spreadsheet(path)
    raw = path.read_bytes()
    sheets = workbook(raw)
    assert [s.title for s in sheets] == ["검토", "원본"]
    sheet = sheets[0]
    assert sheet.cells[1, 1][0] == "보고 2" and sheet.cells[4, 2][0] == "12,345"
    assert sheet.widths[2] == 21 and sheet.heights[1] == 28
    assert sheet.merges == [(1, 1, 1, 3)] and sheet.cells[1, 1][1]["bold"]
    out = tmp_path / "copy.xlsx"
    with pytest.raises(ValueError):
        cell_copy(path, raw, sheet.part, "C4", "3", out)
    cell_copy(path, raw, sheet.part, "A1", "공유 & 검토", out)
    assert path.read_bytes() == raw and workbook(out.read_bytes())[0].cells[1, 1][0] == "공유 & 검토"
    with ZipFile(out) as z:
        assert b"<f>B4+1</f>" in z.read(sheet.part)
    with pytest.raises(FileExistsError):
        cell_copy(path, raw, sheet.part, "B4", "234", out)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        cell_copy(path, raw, sheet.part, "B4", "123", out)


def test_static_web_preview_links_local_styles_only(tmp_path):
    folder = tmp_path / "web"
    folder.mkdir()
    css, html = folder / "style.css", folder / "index.html"
    css.write_text("p{color:green}", encoding="utf8")
    (tmp_path / "private.css").write_text("PRIVATE", encoding="utf8")
    html.write_text('<link rel="stylesheet" href="style.css"><link rel="stylesheet" href="../private.css">'
                    '<script>forbidden()</script><img src="https://example.com/b.png">'
                    '<p onclick="bad()">제목</p>', encoding="utf8")
    page = web_page(html, html.read_text(encoding="utf8"))
    assert "제목" in page and "color:green" in page and "Content-Security-Policy" in page
    for value in ("forbidden()", "PRIVATE", "example.com", "onclick"):
        assert value not in page
    updated = web_page(css, "p{color:red}", html, 390)
    assert "color:red" in updated and "color:green" not in updated and "390px" in updated
    assert css.read_text(encoding="utf8") == "p{color:green}"


def test_rich_widgets_and_pdf_navigation(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication, QWidget
    from PyQt6.QtGui import QPainter, QPdfWriter, QColor, QFont, QFontDatabase
    from PyQt6.QtTest import QTest
    from PyQt6.QtCore import QModelIndex
    from pyquaddir_viewer import DocumentView, prepare
    from pyquaddir_jobs import Jobs
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.main_window = host
    host.jobs = Jobs(host)
    book = tmp_path / "order.xlsx"
    spreadsheet(book)
    view = DocumentView(host, book, prepare(book, Event()))
    assert view.grid.columnSpan(0, 0) == 3
    view.tabs.setCurrentIndex(1)
    assert view.grid.model().index(0, 0).data() == "보고 1"
    md = DocumentView(host, tmp_path / "sample.md", ("source", "# 제목"))
    assert md.text.toPlainText() == "제목"
    tree = DocumentView(host, tmp_path / "sample.json", ("source", '{"a":1}'))
    assert tree.tree.topLevelItem(0).child(0).text(1) == "1"
    tree.display("{")
    assert tree.stack.currentWidget() == tree.text
    path = tmp_path / "sample.pdf"
    writer = QPdfWriter(str(path))
    # The Windows offscreen platform can start with an empty font database.
    if os.name == "nt":
        QFontDatabase.addApplicationFont(str(Path(os.environ["SystemRoot"]) / "Fonts" / "arial.ttf"))
    pen = QPainter(writer)
    pen.setFont(QFont("Arial", 10))
    pen.fillRect(100, 100, 300, 300, QColor("red"))
    writer.newPage()
    pen.fillRect(100, 100, 300, 300, QColor("blue"))
    pen.drawText(100, 750, "second")
    pen.end()
    del pen, writer
    pdf = DocumentView(host, path, prepare(path, Event()))
    assert pdf.doc.pageCount() == 2
    pdf.page.setValue(2)
    assert pdf.pdf.pageNavigator().currentPage() == 1
    pdf.page.setValue(1)
    pdf.query.setText("second")
    for _ in range(100):
        if pdf.match.rowCount(QModelIndex()):
            break
        QTest.qWait(25)
    pdf.next_match()
    assert pdf.page.value() == 2 and "1 / 1" in pdf.note.text()
    path.rename(tmp_path / "renamed.pdf")
    host.jobs.shutdown()
    host.close()
    app.processEvents()
