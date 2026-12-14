"""Real files only in isolated temporary folders."""
from concurrent.futures import CancelledError
import os
from pathlib import Path
from threading import Event
from zipfile import ZipFile

import pytest

from pyquaddir_work import Store, compare, families, next_name, restore_record, version
from pyquaddir_transfers import transfer
from pyquaddir_replace import Matcher, Query, apply_file, candidates, inspect_file
from pyquaddir_search import search


def test_revision_order_and_names(tmp_path):
    names = ["공통_BO_v0.09_20261214.xlsx", "공통_BO_v0.10_교정본_20261211.xlsx",
             "공통_BO_v0.02_최종.xlsx", "공통_BO_v0.02.pptx", "~$공통_BO_v0.03.xlsx"]
    for name in names:
        (tmp_path/name).touch()
    groups = families(tmp_path, Event())
    assert len(groups) == 2
    rows = groups["공통_bo", ".xlsx"]
    assert [r.path.name for r in rows] == [names[1], names[0], names[2]]
    assert next_name(names[1]) == "공통_BO_v0.11_교정본_20261211.xlsx"
    assert next_name("초안.md") == "초안_v0.01.md"
    assert version("가이드_v1.9.01.txt")[1] == (1, 9, 1)


def test_store_baskets_conflict_and_rollback(tmp_path):
    old = Store(tmp_path)
    path = tmp_path/"원문.md"
    path.touch()
    other = Store(tmp_path)
    assert old.add([path, str(path)]) == 1
    with pytest.raises(ValueError):
        other.trash(path)
    assert path.exists() and not other.data["history"]
    assert Store(tmp_path).data["baskets"]["기본"] == [str(path)]


def test_recover_trash_without_overwriting(tmp_path):
    path = tmp_path/"문서.txt"
    path.write_bytes(b"original")
    Store(tmp_path/"profile").trash(path)
    store = Store(tmp_path/"profile")
    row = store.data["history"][0]
    assert not path.exists()
    assert list(candidates([tmp_path], True, Event())) == [(store.path, "")]
    assert search(tmp_path, [], dict(scope=1, hidden=True, extension="txt"),
                  None, set(), Event(), lambda *args: None) == 0
    path.touch()
    with pytest.raises(FileExistsError):
        restore_record(row)
    path.unlink()
    restore_record(row)
    store.finish(row)
    assert path.read_bytes() == b"original"
    with pytest.raises(ValueError):
        restore_record(row)


def test_directory_trash_and_archive_privacy(tmp_path):
    from pyquaddir import compress_items_to_archive
    folder = tmp_path/"업무"
    folder.mkdir()
    nested = folder/"검토"
    nested.mkdir()
    (nested/"private.txt").touch()
    store = Store(tmp_path/"profile")
    row = store.trash(nested)
    archive = tmp_path/"shared.zip"
    assert compress_items_to_archive([str(folder)], str(archive))[0]
    with ZipFile(archive) as book:
        assert book.namelist() == ["업무/"]
    restore_record(row)
    assert (nested/"private.txt").exists()


def test_persistent_rename_cyclic_and_late_edit(tmp_path):
    a, b = tmp_path/"A.md", tmp_path/"B.md"
    a.write_bytes(b"second")
    b.write_bytes(b"first")
    store = Store(tmp_path)
    store.rename([(a, b), (b, a)], "cycle1")
    restore_record(Store(tmp_path).data["history"][0])
    assert a.read_bytes() == b"first" and b.read_bytes() == b"second"
    c = tmp_path/"C.md"
    a.rename(c)
    row = store.rename([(a, c)])
    c.write_bytes(b"changed")
    with pytest.raises(ValueError):
        restore_record(row)
    assert not a.exists() and c.read_bytes() == b"changed"


@pytest.mark.parametrize("changed", ["backup", "source", "neither"])
def test_backup_recovery(tmp_path, changed):
    p = tmp_path/"자료.txt"
    p.write_bytes(b"old text")
    result = inspect_file(p, Matcher(Query("old", "new")))
    saved = apply_file(result, result.hits, True)
    Store(tmp_path).content(saved)
    row = Store(tmp_path).data["history"][0]
    if changed == "neither":
        restore_record(row)
        assert p.read_bytes() == b"old text"
    else:
        (p if changed == "source" else saved.backup).write_bytes(b"later")
        with pytest.raises(ValueError):
            restore_record(row)
        assert p.read_bytes() == (b"later" if changed == "source" else b"new text")


def test_text_insert_and_delete(tmp_path):
    a, b = tmp_path/"before.md", tmp_path/"after.md"
    a.write_bytes(b"A\nB\nC\nD")
    b.write_bytes(b"B\nC\nX\nE")
    changes = compare(a, b, Event())[2]
    assert [r[0] for r in changes] == ["삭제", "수정", "추가"]
    assert changes[1][1:] == ("4행", "D", "3행", "X")


@pytest.mark.parametrize("suffix", [".pptx", ".docx", ".hwpx"])
def test_body_differences(tmp_path, suffix):
    a, b = tmp_path/("old"+suffix), tmp_path/("new"+suffix)
    part, ns = {
        ".pptx": ("ppt/slides/slide1.xml", "http://schemas.openxmlformats.org/drawingml/2006/main"),
        ".docx": ("word/document.xml", "http://schemas.openxmlformats.org/wordprocessingml/2006/main"),
        ".hwpx": ("Contents/section0.xml", "http://www.hancom.co.kr/hwpml/2011/paragraph"),
    }[suffix]
    for path, word in [(a, "수정 전"), (b, "수정 후")]:
        with ZipFile(path, "w") as z:
            z.writestr(part, f'<root xmlns:x="{ns}"><x:p><x:r><x:t>{word}</x:t></x:r></x:p></root>')
            if suffix == ".pptx":
                z.writestr("ppt/presentation.xml", "<root><sldId/></root>")
    changes = compare(a, b, Event())[2]
    assert len(changes) == 1 and changes[0][2::2] == ("수정 전", "수정 후")
    assert changes[0][1] == ("슬라이드 1" if suffix == ".pptx" else "문단 1")


def test_sheet_formula_with_unchanged_cache(tmp_path):
    a, b = tmp_path/"old.xlsx", tmp_path/"new.xlsx"
    for path, formula in [(a, "A1"), (b, "B1")]:
        with ZipFile(path, "w") as z:
            z.writestr("xl/workbook.xml", '<root><sheet name="검토"/></root>')
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1">'
                       f'<c r="C1"><f>{formula}</f><v>1</v></c></row></sheetData></worksheet>')
    row, = compare(a, b, Event())[2]
    assert row[1] == row[3] == "검토 · C1"
    assert row[2].startswith("=A1") and row[4].startswith("=B1")


def test_transfer_structure_collision_and_nesting(tmp_path):
    src = tmp_path/"source"
    dst = tmp_path/"target"
    (src/"nested"/"empty").mkdir(parents=True)
    (src/"nested"/"sample").write_bytes(b"ab")
    (src/".pyquaddir-trash").mkdir()
    def run(mode, dest):
        transfer(src, dest, mode, lambda: None, lambda *args: None)
    run("tree", dst)
    assert (dst/"nested"/"empty").is_dir() and not (dst/"nested"/"sample").exists()
    assert not (dst/".pyquaddir-trash").exists()
    with pytest.raises(FileExistsError):
        run("copy", dst)
    with pytest.raises(ValueError):
        run("move", src/"nested"/"bad")
    run("copy", tmp_path/"copied")
    assert (tmp_path/"copied"/"nested"/"sample").read_bytes() == b"ab"
    run("move", tmp_path/"moved")
    assert not src.exists() and (tmp_path/"moved"/"nested"/"sample").read_bytes() == b"ab"


def test_cancel_before_publish(tmp_path):
    src, dst = tmp_path/"old.bin", tmp_path/"new.bin"
    src.write_bytes(b"A"*8*1024**2)
    cancel = Event()
    def check():
        if cancel.is_set():
            raise CancelledError
    with pytest.raises(CancelledError):
        transfer(src, dst, "copy", check, lambda *args: cancel.set())
    assert src.stat().st_size == 8*1024**2
    assert not dst.exists() and not list(tmp_path.glob(".pyquaddir-transfer-*"))
