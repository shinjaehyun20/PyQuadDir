"""No customer files or mounted destinations are used in these tests."""
from threading import Event

import pytest
import pyquaddir_delivery as delivery


@pytest.fixture
def roots(tmp_path):
    a, b = tmp_path / "작업", tmp_path / "납품"
    a.mkdir()
    b.mkdir()
    return a, b


def scan(roots):
    return delivery.compare(*roots, lambda: None, lambda message: None)


@pytest.mark.parametrize("new,old,status", [
    ("v0.10", "v0.09", "새 버전"), ("v0.8", "v0.10", "대상이 최신"),
    ("v1.0_261213", "v1.0_261214", "대상이 최신"), ("v1.0_rev1", "v1.0_rev2", "대상이 최신"),
    ("v1.0.1_20261213", "v1.0.1_20261214", "대상이 최신"),
    ("v1.0_20261214", "v1.0_261213", "새 버전"), ("20261214", "20261213", "새 버전")])
def test_version_order(roots, new, old, status):
    a, b = roots
    (a / f"설계_{new}.pptx").write_bytes(b"new")
    (b / f"설계_{old}.pptx").write_bytes(b"old")
    _, (row,) = scan(roots)
    assert row.status == status and bool(row.output) == (status == "새 버전")


def test_changed_copy_and_repeat(roots):
    a, b = roots
    src, dst = a / "정책.hwpx", b / "정책.hwpx"
    dst.write_bytes(b"original")
    for i in (1, 2):
        src.write_bytes(bytes([i]))
        folders, (row,) = scan(roots)
        assert row.status == "내용 변경" and row.output.name == f"정책 [변경본 {i:03d}].hwpx"
        delivery.publish(row, folders, lambda: None)
        assert src.read_bytes() == row.output.read_bytes() == bytes([i])
        assert dst.read_bytes() == b"original"
        assert scan(roots)[1][0].status == "내용 동일"
    src.write_bytes(b"original")
    assert scan(roots)[1][0].status == "이전 납품본과 동일"


@pytest.mark.parametrize("change", ["source", "destination", "newer", "collision", "staged"])
def test_change_at_commit(roots, monkeypatch, change):
    a, b = roots
    src, old = a / "화면_v2.pptx", b / "화면_v1.pptx"
    src.write_bytes(b"work")
    old.write_bytes(b"sent")
    folders, (row,) = scan(roots)
    original = delivery.transfer

    def interrupt(*args, **kwargs):
        if change == "source":
            src.write_bytes(b"edit")
        elif change == "destination":
            old.write_bytes(b"peer")
        elif change == "newer":
            (b / "화면_v3.pptx").write_bytes(b"next")
        elif change == "collision":
            row.output.write_bytes(b"peer")
        else:
            check = kwargs["before_publish"]

            def corrupt(path):
                path.write_bytes(b"oops")
                check(path)
            kwargs["before_publish"] = corrupt
        return original(*args, **kwargs)

    monkeypatch.setattr(delivery, "transfer", interrupt)
    result = delivery.send([row], folders, Event(), lambda _: None)
    assert result[row.key].startswith("실패")
    assert not list(b.glob(".pyquaddir-transfer-*"))
    if change == "collision":
        assert row.output.read_bytes() == b"peer"
    else:
        assert not row.output.exists()


def test_scope_and_cancel(roots):
    a, b = roots
    for name in ("~$lock.xlsx", "readme.txt", ".hidden.pdf", "A_v1.pdf", "A_v2.pdf", "B.xlsx"):
        (a / name).write_bytes(b"file")
    (a / "nested").mkdir()
    (a / "nested" / "extra.pdf").write_bytes(b"private")
    folders, rows = scan(roots)
    assert [r.source.name for r in rows] == ["A_v2.pdf", "B.xlsx"]
    cancel = Event()
    cancel.set()
    assert delivery.send(rows, folders, cancel, lambda _: None) == {}
    assert not list(b.iterdir())
    with pytest.raises(ValueError):
        scan((a, a))


def test_duplicate_rank_or_same_bytes(roots):
    a, b = roots
    for name in ("A_v01.pdf", "A_v1.pdf", "B_v2.pdf"):
        (a / name).write_bytes(b"same")
    (b / "B_v1.pdf").write_bytes(b"same")
    _, rows = scan(roots)
    assert [r.status for r in rows] == ["최신본 중복", "내용 동일"]
    assert not any(r.output for r in rows)
