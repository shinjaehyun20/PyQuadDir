import codecs
import os
import zipfile
from unittest.mock import patch

import pytest

from pyquaddir_document_edit import (
    DocumentEditError, EditableDocument, FileChangedError, read_document_preview, supports_edit,
)


@pytest.mark.parametrize("encoding,bom", [
    ("utf-8", codecs.BOM_UTF8), ("utf-16-le", codecs.BOM_UTF16_LE),
    ("utf-16-be", codecs.BOM_UTF16_BE), ("cp949", b""),
])
def test_korean_encoding_mixed_endings_and_final_newline(tmp_path, encoding, bom):
    p = tmp_path / "메모.txt"
    original = "첫 줄\r\n둘째\r셋째\n"
    p.write_bytes(bom + original.encode(encoding))
    d = EditableDocument(p)
    assert d.save({0: "첫 줄\n고친 줄\n셋째\n"})
    assert p.read_bytes() == bom + original.replace("둘째", "고친 줄").encode(encoding)
    assert not d.save({0: d.segments[0].text})
    assert EditableDocument(p).segments[0].text == "첫 줄\n고친 줄\n셋째\n"


def test_disk_and_encoding_failure_keep_original_and_conflicting_edits(tmp_path):
    p = tmp_path / "메모.txt"
    p.write_bytes("한글".encode("cp949"))
    first, later = EditableDocument(p), EditableDocument(p)
    with pytest.raises(DocumentEditError):
        first.save({0: "한글😀"})
    with patch("pyquaddir_document_edit.os.replace", side_effect=PermissionError("in use")):
        with pytest.raises(PermissionError):
            first.save({0: "다른 값"})
    assert p.read_bytes() == "한글".encode("cp949")
    assert list(tmp_path.iterdir()) == [p]
    assert later.save({0: "나중 수정"})
    with pytest.raises(FileChangedError):
        first.save({0: "다른 값"})
    assert p.read_bytes() == "나중 수정".encode("cp949")


def _write_document(p, section):
    word = p.suffix == ".docx"
    part = "word/document.xml" if word else "Contents/section0.xml"
    ns = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main" if word
          else "http://www.hancom.co.kr/hwpml/2011/paragraph")
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           f'<x:body xmlns:x="{ns}" xmlns:other="urn:retained">{section}</x:body>').encode()
    with zipfile.ZipFile(p, "w") as z:
        z.comment = b"example"
        z.writestr("mimetype", "application/hwp+zip" if not word else "application/zip")
        z.writestr(part, xml, compress_type=zipfile.ZIP_DEFLATED)
        if not word:
            z.writestr("Contents/section1.xml", xml)
        z.writestr("media/image.png", b"preserved-image-data")
    return part, xml


@pytest.mark.parametrize("suffix", [".hwpx", ".docx"])
def test_only_selected_table_text_replaced_and_styles_preserved(tmp_path, suffix):
    p = tmp_path / ("본문" + suffix)
    body = ('<x:p><x:r><x:t>같은 값</x:t></x:r></x:p>'
            '<x:tbl><x:tc><x:p><x:r><x:style/><x:t>같은 값</x:t><x:t/></x:r></x:p></x:tc></x:tbl>')
    part, xml = _write_document(p, body)
    d = EditableDocument(p)
    assert "표 셀" in d.segments[1].label
    assert supports_edit(p)
    with zipfile.ZipFile(p) as z:
        other = {n: z.read(n) for n in z.namelist() if n != part}
        names = z.namelist()
    assert d.save({1: "변경 & <문구>", 2: "뒤"})
    with zipfile.ZipFile(p) as z:
        expected = xml.replace("<x:style/><x:t>같은 값</x:t><x:t/>".encode(),
                               "<x:style/><x:t>변경 &amp; &lt;문구&gt;</x:t><x:t>뒤</x:t>".encode())
        assert z.read(part) == expected
        assert z.namelist() == names
        assert z.comment == b"example"
        assert all(z.read(n) == before for n, before in other.items())
    assert [s.text for s in EditableDocument(p).segments[:3]] == ["같은 값", "변경 & <문구>", "뒤"]
    assert "변경 & <문구>뒤" in read_document_preview(p)
    with pytest.raises(DocumentEditError):
        d.save({1: "구조 변경\n줄바꿈"})


def test_word_space_preservation(tmp_path):
    p = tmp_path / "예.docx"
    part, _ = _write_document(p, '<x:p><x:r><x:t>첫째</x:t><x:t>둘째</x:t>'
                              '<x:t xml:space="default">셋째</x:t></x:r></x:p>')
    d = EditableDocument(p)
    assert d.save({0: " 첫째 ", 2: " 셋째"})
    with zipfile.ZipFile(p) as z:
        assert z.read(part).count(b'xml:space="preserve"') == 2
    assert read_document_preview(p) == " 첫째 둘째 셋째"


def test_korean_preview_respects_inline_controls_and_protects_mixed_text(tmp_path):
    p = tmp_path / "탭.hwpx"
    part, before = _write_document(p, '<x:p><x:r><x:t>왼쪽<x:tab/>오른쪽</x:t>'
                                   '<x:t>본문</x:t></x:r></x:p><x:p/>')
    assert read_document_preview(p).startswith("왼쪽\t오른쪽본문\n")
    d = EditableDocument(p)
    assert [s.text for s in d.segments] == ["본문", "본문"]
    assert d.save({0: "수정"})
    with zipfile.ZipFile(p) as z:
        assert z.read(part) == before.replace("본문".encode(), "수정".encode())


@pytest.mark.parametrize("encoding,bom", [
    ("utf-8", b""), ("utf-8", codecs.BOM_UTF8), ("utf-16-le", codecs.BOM_UTF16_LE),
    ("cp949", b""),
])
def test_hwpx_cache_changes_only_the_selected_repeated_run(tmp_path, encoding, bom):
    p = tmp_path / "표.hwpx"
    body = ('<x:p><x:r><x:t>제목</x:t><x:tbl><x:tr>'
            '<x:tc><x:p><x:r><x:t>동일</x:t></x:r></x:p></x:tc>'
            '<x:tc><x:p><x:r><x:t>동일</x:t></x:r><x:r><x:t>서식</x:t></x:r></x:p></x:tc>'
            '</x:tr></x:tbl></x:r></x:p>')
    part, _ = _write_document(p, body)
    before = "\r\n제목<동일><동일서식>\r\n제목<동일><동일서식>\r\n"
    after = "\r\n제목<동일><변경서식>\r\n제목<동일><동일서식>\r\n"
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("Preview/PrvText.txt", bom + before.encode(encoding))
        z.writestr("Preview/PrvImage.png", b"existing-thumbnail")
    with zipfile.ZipFile(p) as z:
        entries = {n: z.read(n) for n in z.namelist()}
    d = EditableDocument(p)
    assert d.save({2: "변경"})
    with zipfile.ZipFile(p) as z:
        assert set(entries) - set(z.namelist()) == {"Preview/PrvImage.png"}
        assert {n for n in z.namelist() if entries[n] != z.read(n)} == {part, "Preview/PrvText.txt"}
        assert z.read("media/image.png") == entries["media/image.png"]
        assert z.read("Preview/PrvText.txt") == bom + after.encode(encoding)
    assert EditableDocument(p).segments[2].text == "변경"


def test_hwpx_stale_cache_rebuilds_rows_and_mixed_styled_text(tmp_path):
    p = tmp_path / "본문.hwpx"
    body = ('<x:p><x:r><x:t>첫째</x:t><x:tbl><x:tr><x:tc><x:p><x:r><x:t>옛</x:t>'
            '<x:t>뒤</x:t></x:r></x:p></x:tc></x:tr><x:tr><x:tc><x:p><x:r>'
            '<x:t>왼<x:tab/>오른</x:t></x:r></x:p></x:tc></x:tr></x:tbl></x:r></x:p>')
    _write_document(p, body)
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("Preview/PrvText.txt", "이전 판본\r\n".encode())
    d = EditableDocument(p)
    assert d.save({1: "새"})
    with zipfile.ZipFile(p) as z:
        assert z.read("Preview/PrvText.txt").decode() == "첫째<새뒤>\r\n<왼\t오른>\r\n첫째<옛뒤>\r\n<왼\t오른>"


def test_hwpx_empty_styled_runs_keep_xml_order_when_edited_in_reverse(tmp_path):
    p = tmp_path / "서식.hwpx"
    _write_document(p, '<x:p><x:r><x:t/></x:r><x:r><x:t/></x:r><x:r><x:t>본문</x:t></x:r></x:p>')
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("Preview/PrvText.txt", "본문\r\n본문".encode())
    assert EditableDocument(p).save({1: "둘", 0: "하나"})
    with zipfile.ZipFile(p) as z:
        assert z.read("Preview/PrvText.txt").decode() == "하나둘본문\r\n본문"


@pytest.mark.parametrize("part,metadata", [
    ("Contents/content.hpf", '<package><item href="../Preview/%50rvImage.png"/></package>'),
    ("META-INF/manifest.xml", '<manifest><resource>Preview/Prv&#x49;mage.png</resource></manifest>'),
    ("Contents/resource.xml", '<image src="Preview/PrvImage.png"/>'),
    ("META-INF/seal.xml", '<Signature xmlns="http://www.w3.org/2000/09/xmldsig#"/>'),
    ("META-INF/signatures.xml", '<signatures/>'),
])
def test_referenced_or_signed_thumbnail_fails_before_replacing_original(tmp_path, part, metadata):
    p = tmp_path / "보호.hwpx"
    _write_document(p, '<x:p><x:r><x:t>원래</x:t></x:r></x:p>')
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("Preview/PrvImage.png", b"cover")
        z.writestr("BinData/image1.png", b"embedded-document-image")
        z.writestr(part, metadata.encode("utf-16"))
    before = p.read_bytes()
    with pytest.raises(DocumentEditError, match="편집기"):
        EditableDocument(p).save({0: "저장"})
    assert p.read_bytes() == before


def test_ui_keeps_multiple_paragraph_drafts_and_validates_save(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication, QWidget
    from pyquaddir_document_edit import DocumentEditPane
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    word = tmp_path / "두 문단.docx"
    _write_document(word, '<x:p><x:r><x:t>첫째</x:t></x:r></x:p>'
                    '<x:tc><x:p><x:r><x:t>표 문단</x:t></x:r></x:p></x:tc>')
    baseline = word.read_bytes()
    pane = DocumentEditPane(host, lambda: None)
    pane.set_target(word)
    pane.edit_button.click()
    pane.editor.setPlainText("첫 문단 수정")
    pane.selector.setCurrentIndex(1)
    pane.editor.setPlainText("표\n문단 수정")
    assert not pane.save_document()
    assert word.read_bytes() == baseline
    pane.selector.setCurrentIndex(0)
    assert pane.editor.toPlainText() == "첫 문단 수정"
    pane.selector.setCurrentIndex(1)
    assert pane.editor.toPlainText() == "표\n문단 수정"
    pane.editor.setPlainText("표 문단 수정")
    pane.save_button.click()
    app.processEvents()
    assert read_document_preview(word) == "첫 문단 수정\n표 문단 수정"
    host.close()


def test_ui_draft_stays_pinned_and_saves_the_edited_file(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget
    from pyquaddir_document_edit import DocumentEditPane
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    first, second = tmp_path / "원본.txt", tmp_path / "다음.txt"
    first.write_bytes(codecs.BOM_UTF8 + "원래\r\n본문".encode())
    second.write_bytes(b"next")
    finished, saved = [], []
    pane = DocumentEditPane(host, lambda: finished.append(pane.target_path))
    pane.saved.connect(saved.append)
    assert not pane.set_target(first)
    assert first.read_bytes().startswith(codecs.BOM_UTF8)
    pane.edit_button.click()
    pane.editor.setPlainText("수정\n본문")
    assert pane.set_target(second)
    assert pane.document.path == first
    assert pane.editor.toPlainText() == "수정\n본문"
    pane.save_button.click()
    app.processEvents()
    assert finished == [str(second)] and saved == [str(first)]
    assert first.read_bytes() == codecs.BOM_UTF8 + "수정\r\n본문".encode()
    assert second.read_bytes() == b"next"
    assert not pane.set_target(tmp_path / "unknown.hwp")
    assert pane.edit_button.isHidden()
    pane.set_target(first)
    pane.edit_button.click()
    pane.editor.setPlainText("별도 초안")
    first.write_bytes("외부에서 수정".encode())
    assert not pane.save_document()
    assert "원본이 변경" in pane.status_label.text()
    assert pane.editor.toPlainText() == "별도 초안"
    assert pane.set_target(first)

    def choose(role):
        def click():
            prompt = QApplication.activeModalWidget()
            next(btn for btn in prompt.buttons() if prompt.buttonRole(btn) == role).click()
        QTimer.singleShot(0, click)

    choose(QMessageBox.ButtonRole.RejectRole)
    assert not pane.request_leave()
    assert pane.editor.toPlainText() == "별도 초안"
    choose(QMessageBox.ButtonRole.DestructiveRole)
    assert pane.request_leave()
    assert pane.document is None
    assert first.read_text(encoding="utf-8") == "외부에서 수정"
    host.close()
