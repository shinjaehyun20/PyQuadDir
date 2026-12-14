"""Search only disposable, explicitly registered folders."""
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event
from zipfile import ZipFile
import os

import pytest

import pyquaddir_index as idx


@pytest.fixture
def library(tmp_path):
    root = tmp_path / "업무 자료"
    root.mkdir()
    return tmp_path / ".pyquaddir-index.sqlite3", root


def build(db, root, content=True, **kw):
    return idx.build(db, root, content, Event(), lambda _: None, **kw)


def hits(db, project, term, mode="both"):
    rows = []
    count = idx.lookup(db, project, term, mode, Event(), rows.extend)
    assert count == len(rows)
    return {Path(row[0]).name for row, state in rows}


def test_name_only_is_private_and_persistent(library, monkeypatch):
    db, root = library
    (root / "설계서_김민수.txt").write_text("개인정보", encoding="utf8")
    (root / ".pyquaddir-backups").mkdir()
    (root / ".pyquaddir-backups" / "설계.docx").touch()
    (root / "~$기밀.pptx").touch()
    (root / ".git").mkdir()
    (root / ".git" / "internal.pdf").touch()
    monkeypatch.setattr(idx, "body", lambda *a: pytest.fail("Unexpected content access"))
    project = build(db, root, False)
    assert project.total == 1 and project.indexed == 0
    assert idx.projects(db) == [project]
    assert hits(db, project, "설계") == {"설계서_김민수.txt"}
    assert hits(db, project, "설계서") == {"설계서_김민수.txt"}
    assert not hits(db, project, "정보")
    assert not hits(db, project, "김민수", "body")


@pytest.mark.parametrize("term", ["설", "설계", "한국어 설계", '책 "본문"', "A+B", "50%", "%", "CASE", "설계"])
def test_short_and_literal_matches(library, term):
    db, root = library
    (root / "기획.md").write_text('한국어   설계 책 "본문" a+b 50% Case', encoding="utf8")
    project = build(db, root)
    assert hits(db, project, term, "body") == {"기획.md"}
    assert not hits(db, project, term, "name")


def test_project_isolation_and_removal(library):
    db, root = library
    other = root.parent / "외부 자료"
    other.mkdir()
    (root / "A.md").write_text("기획 회의록", encoding="utf8")
    (other / "B.md").write_text("기획 회의록", encoding="utf8")
    x, y = build(db, root), build(db, other)
    for term in ("기획", "회의록"):
        assert hits(db, x, term) == {"A.md"}
        assert hits(db, y, term, "body") == {"B.md"}
    idx.remove(db, x.root)
    assert idx.projects(db) == [y] and hits(db, y, "기획") == {"B.md"}
    assert (root / "A.md").is_file()
    with pytest.raises(ValueError):
        hits(db, x, "회의록")
    with pytest.raises(ValueError):
        build(db, root, refresh=True)


def test_content_change_even_when_timestamps_preserved(library):
    db, root = library
    f = root / "사용자.txt"
    f.write_bytes(b"first")
    old = build(db, root)
    st = f.stat()
    f.write_bytes(b"later")
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
    new = build(db, root, refresh=True, force=True)
    assert not hits(db, new, "first") and hits(db, new, "later") == {f.name}
    with pytest.raises(ValueError):
        hits(db, old, "first")
    name_only = build(db, root, False)
    assert hits(db, name_only, "사용자") and not hits(db, name_only, "later")


def test_folder_identity_replacement(library):
    db, root = library
    (root / "one.txt").write_bytes(b"alpha")
    project = build(db, root)
    root.rename(root.with_name("기존"))
    root.mkdir()
    (root / "two.txt").write_bytes(b"beta")
    with pytest.raises(ValueError, match="교체"):
        build(db, root, refresh=True)
    with pytest.raises(ValueError):
        hits(db, project, "alpha")
    assert idx.projects(db) == [project]
    assert hits(db, build(db, root), "beta") == {"two.txt"}


def test_abort_rolls_back_and_unmodified_document_is_not_reopened(library, monkeypatch):
    db, root = library
    f = root / "A.md"
    f.write_bytes(b"original")
    build(db, root)
    monkeypatch.setattr(idx, "body", lambda *a: pytest.fail("unchanged body was reopened"))
    previous = build(db, root, refresh=True)
    (root / "B.bin").touch()
    stop = Event()
    with pytest.raises(CancelledError):
        idx.build(db, root, True, stop, lambda _: stop.set(), refresh=True)
    assert idx.projects(db) == [previous]
    assert not hits(db, previous, "B.bin")
    f.unlink()
    updated = build(db, root, refresh=True)
    assert hits(db, updated, "b.bin") and not hits(db, updated, "original")


def test_package_text_and_invalid_files(library):
    db, root = library
    f = root / "문서.docx"
    with ZipFile(f, "w") as doc:
        doc.writestr("word/document.xml", "<doc><p><r><t>공통</t></r><r><t>가이드</t></r></p></doc>")
    (root / "고장.hwpx").write_bytes(b"invalid")
    (root / "범위.csv").write_bytes("비용관리".encode("cp949"))
    project = build(db, root)
    assert project.indexed == 2 and project.skipped == 1
    assert hits(db, project, "통가이") == {f.name}
    assert hits(db, project, "비용관리") == {"범위.csv"}
    assert hits(db, project, "", "issues") == {"고장.hwpx"}
    f.write_bytes(b"bad")
    updated = build(db, root, refresh=True)
    assert not hits(db, updated, "공통가이드")
    assert hits(db, updated, "문서", "name") == {f.name}


def test_limits(library, monkeypatch):
    db, root = library
    monkeypatch.setattr(idx, "MAX_CHARS", 5)
    monkeypatch.setattr(idx, "MAX_BYTES", 20)
    (root / "a.md").write_bytes(b"first second")
    (root / "b.md").write_bytes(b"third" * 20)
    project = build(db, root)
    assert project.skipped == 2 and project.indexed == 1
    assert hits(db, project, "first") == {"a.md"}
    assert not hits(db, project, "second")
    assert hits(db, project, "", "issues") == {"a.md", "b.md"}
