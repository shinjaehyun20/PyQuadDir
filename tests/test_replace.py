"""Content replacement must respect search scope, formatting and file revisions."""
import os
from pathlib import Path
import shutil
from threading import Event
from zipfile import ZipFile

import pytest

from pyquaddir_document_edit import EditableDocument
from pyquaddir_replace import (BACKUPS, Matcher, Query, apply_file, candidates, inspect_file, restore)


@pytest.mark.parametrize("suffix", [".txt", ".md", ".html", ".css", ".js", ".json"])
def test_selection_backup_and_late_conflict(tmp_path, suffix):
    p = tmp_path / ("sample" + suffix)
    original = b"\xef\xbb\xbf" + "그룹 A\r\n그룹 a\r\n".encode()
    p.write_bytes(original)
    result = inspect_file(p, Matcher(Query("그룹 A", "수정")))
    assert [h.label for h in result.hits] == ["1행 · 1열", "2행 · 1열"]
    assert len(inspect_file(p, Matcher(Query("그룹 A", case=True))).hits) == 1
    first = apply_file(result, result.hits[1:])
    again = apply_file(result, result.hits)
    assert p.read_bytes() == original
    assert first.output != again.output and first.output.read_bytes().endswith("그룹 A\r\n수정\r\n".encode())
    saved = apply_file(result, result.hits, overwrite=True)
    assert saved.backup.read_bytes() == original and saved.output == p
    with pytest.raises(ValueError):
        apply_file(result, result.hits)
    restore(saved)
    assert p.read_bytes() == original
    saved = apply_file(result, result.hits, True)
    p.write_text("나중 변경", encoding="utf8")
    with pytest.raises(ValueError):
        restore(saved)
    assert p.read_text(encoding="utf8") == "나중 변경"


def test_regex_emoji_and_deletion(tmp_path):
    p = tmp_path / "파일.txt"
    p.write_text("😀문서12 문서3", encoding="utf8")
    result = inspect_file(p, Matcher(Query(r"문서(\d+)", r"자료\1", regex=True)))
    assert apply_file(result, result.hits).output.read_text(encoding="utf8") == "😀자료12 자료3"
    result = inspect_file(p, Matcher(Query("문서")))
    assert apply_file(result, result.hits).output.read_text(encoding="utf8") == "😀12 3"
    for pattern in ("(", "(?=문서)", ".*?"):
        with pytest.raises(ValueError):
            inspect_file(p, Matcher(Query(pattern, regex=True)))


def test_nested_scope_and_protected_copies(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    top = tmp_path / "sample.md"
    top.touch()
    child = sub / "nested.txt"
    child.touch()
    folder = tmp_path / BACKUPS
    folder.mkdir()
    (folder / "private.txt").touch()
    assert list(candidates([tmp_path], False, Event())) == [(top, "")]
    assert set(candidates([tmp_path, sub, top], True, Event())) == {(top, ""), (child, "")}
    stop = Event()
    stop.set()
    assert not list(candidates([tmp_path], True, stop))


@pytest.mark.parametrize("suffix", [".docx", ".hwpx", ".pptx"])
def test_office_repeated_body_and_styled_boundaries(tmp_path, suffix):
    p = tmp_path / ("공통가이드" + suffix)
    ns, part = {
        ".docx": ("http://schemas.openxmlformats.org/wordprocessingml/2006/main", "word/document.xml"),
        ".hwpx": ("http://www.hancom.co.kr/hwpml/2011/paragraph", "Contents/section0.xml"),
        ".pptx": ("http://schemas.openxmlformats.org/drawingml/2006/main", "ppt/slides/slide1.xml"),
    }[suffix]
    data = (f'<x:p xmlns:x="{ns}"><x:r><x:t>문구 문구</x:t></x:r>'
            '<x:r style="strong"><x:t>추가</x:t></x:r></x:p>')
    with ZipFile(p, "w") as z:
        z.writestr(part, data)
        z.writestr("media/image.png", b"original")
        if suffix == ".pptx":
            z.writestr("ppt/presentation.xml", '<root xmlns:r="urn:r"><sldId r:id="one"/></root>')
            z.writestr("ppt/_rels/presentation.xml.rels",
                       '<Relationships><Relationship Id="one" Target="slides/slide1.xml"/></Relationships>')
    blocked = inspect_file(p, Matcher(Query("문구추가", "새 값")))
    assert len(blocked.hits) == 1 and blocked.hits[0].reason
    with pytest.raises(ValueError):
        apply_file(blocked, blocked.hits)
    result = inspect_file(p, Matcher(Query("문구", "내용 & 자료")))
    assert len(result.hits) == 2
    copy = apply_file(result, result.hits)
    with ZipFile(copy.output) as z:
        assert z.read("media/image.png") == b"original"
        assert z.read(part).decode() == data.replace("문구", "내용 &amp; 자료")
    assert EditableDocument(p).segments[0].text == "문구 문구"


def test_excel_formula_and_shared_style_protection(tmp_path):
    p = tmp_path / "book.xlsx"
    with ZipFile(p, "w") as z:
        z.writestr("xl/workbook.xml", '<root xmlns:r="urn:r"><sheet name="검토" r:id="one"/></root>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships><Relationship Id="one" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", '<sst><si><r><t>문구</t></r></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1">'
                   '<c r="A1" t="inlineStr"><is><t>문구</t></is></c>'
                   '<c r="B1" t="inlineStr"><is><t>문구</t></is></c>'
                   '<c r="C1" t="s"><v>0</v></c><c r="D1" t="str"><f>A1</f><v>문구</v></c>'
                   '</row></sheetData></worksheet>')
    result = inspect_file(p, Matcher(Query("문구", "변경")))
    assert len(result.hits) == 4 and [bool(h.reason) for h in result.hits] == [False, False, True, True]
    copy = apply_file(result, result.hits[:2])
    with ZipFile(copy.output) as z:
        content = z.read("xl/worksheets/sheet1.xml").decode()
        assert content.count("변경") == 2 and "<f>A1</f><v>문구</v>" in content


def test_real_hwp_multiple_occurrences(tmp_path):
    sample = (Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
              / "Hnc/Office 2024/HOffice130/Bin/HncPrivacy/Summary_Report_Template.hwp")
    if not sample.is_file() or os.name != "nt":
        pytest.skip("Hancom 2024 template required")
    p = tmp_path / "검색.hwp"
    shutil.copyfile(sample, p)
    result = inspect_file(p, Matcher(Query("검사", "조사")))
    assert len(result.hits) == 3
    for n in (1, 3):
        dest = apply_file(result, result.hits[:n]).output
        assert len(inspect_file(dest, Matcher(Query("조사"))).hits) == n
        from pyquaddir_hwp_preview import legacy_preview
        assert legacy_preview(dest).count("조사") == n
        from pyquaddir_work import compare
        changes = compare(p, dest, Event())[2]
        assert sum(row[4].count("조사") for row in changes) == n
    assert p.read_bytes() == sample.read_bytes()


def test_review_and_selection_ui(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QApplication, QWidget, QMessageBox
    from PyQt6.QtCore import Qt
    from pyquaddir_jobs import Jobs
    from pyquaddir_replace_ui import ReplaceDialog
    from pyquaddir_menu_selftest import wait_for_jobs
    app = QApplication.instance() or QApplication([])
    win = QWidget()
    win.jobs = Jobs(win)
    paths = [tmp_path / "첫째.txt", tmp_path / "둘째.md"]
    for path in paths:
        path.write_bytes("업무 1 업무 2".encode())
    d = ReplaceDialog(win, win, paths)
    d.show()
    d.find.setText("업무")
    d.to.setText("보고")
    d.search.click()
    wait_for_jobs(win)
    assert len(d.items) == 4 and len(d.files) == 2
    d.next.click()
    assert d.tree.currentItem() == d.items[1] and "보고" in d.preview.toPlainText()
    d.files[1].setCheckState(0, Qt.CheckState.Unchecked)
    d.items[0].setCheckState(0, Qt.CheckState.Unchecked)
    assert d.selected == {0: {1}, 1: set()}
    d.overwrite.setChecked(True)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    d.apply_all.click()
    wait_for_jobs(win)
    assert paths[0].read_bytes().decode() == "업무 1 보고 2"
    assert paths[1].read_bytes().decode() == "업무 1 업무 2"
    d.undo.click()
    wait_for_jobs(win)
    assert paths[0].read_bytes() == paths[1].read_bytes()
    d.overwrite.setChecked(False)
    d.run()
    wait_for_jobs(win)
    d.one.click()
    wait_for_jobs(win)
    assert (tmp_path / "첫째_수정.txt").read_bytes().decode() == "보고 1 업무 2"
    d.close()
    win.jobs.shutdown()
    win.close()
    app.processEvents()



def test_cp949_incompatible_character_and_restore_integrity(tmp_path):
    path = tmp_path / "기존.txt"
    path.write_bytes("한글 문서".encode("cp949"))
    blocked = inspect_file(path, Matcher(Query("문서", "😀")))
    assert blocked.hits[0].reason
    with pytest.raises(ValueError):
        apply_file(blocked, blocked.hits, True)
    current = inspect_file(path, Matcher(Query("문서", "자료")))
    saved = apply_file(current, current.hits, True)
    saved.backup.write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        restore(saved)
    assert path.read_bytes().decode("cp949") == "한글 자료"


def test_locked_target_and_overlapping_results(tmp_path, monkeypatch):
    import pyquaddir_replace as engine
    path = tmp_path / "보고.md"
    path.write_bytes(b"one two one")
    result = inspect_file(path, Matcher(Query("one", "three")))
    with pytest.raises(ValueError):
        apply_file(result, [result.hits[0]] * 2, True)

    def blocked(*args):
        raise PermissionError("locked")

    monkeypatch.setattr(engine.os, "replace", blocked)
    with pytest.raises(PermissionError):
        apply_file(result, result.hits, True)
    assert path.read_bytes() == b"one two one"
    assert next((tmp_path / BACKUPS).iterdir()).read_bytes() == path.read_bytes()
