"""Compare one level of design documents and publish checked, immutable copies."""
from collections import defaultdict
from concurrent.futures import CancelledError
from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat

from pyquaddir_transfers import safe_directory, transfer, _digest
from pyquaddir_work import identity, version, _check_path

DOCUMENTS = {".ppt", ".pptx", ".doc", ".docx", ".xls", ".xlsx", ".hwp", ".hwpx", ".pdf"}
COPY = re.compile(r" \[변경본 (\d{3,})\]$")
DATE = re.compile(r"[ _.-]((?:20)?\d{6})$")
REV = re.compile(r"(?i)[ _.-]rev(\d+)$")


@dataclass(frozen=True)
class Document:
    path: Path
    rank: tuple
    serial: int


@dataclass(frozen=True)
class Row:
    key: tuple
    source: Path
    previous: Path | None
    status: str
    output: Path | None = None
    digest: bytes = b""
    baseline: bytes = b""


def _document(path):
    stem = path.stem
    copy = COPY.search(stem)
    if copy:
        stem = stem[:copy.start()]
    date = DATE.search(stem)
    base = stem[:date.start()] if date else stem
    revision = REV.search(base)
    base = base[:revision.start()] if revision else base
    _, number, match = version(base + path.suffix)
    # Do not drop ambiguous suffixes such as "(2)" or other project identifiers.
    title = (base[:match.start()] + base[match.end():]).strip(" ._-") if match else base
    date_number = int(date[1]) if date else 0
    if date and len(date[1]) == 6:
        date_number += 20000000
    rank = (number, int(revision[1]) if revision else 0, date_number)
    return (title.strip().casefold(), path.suffix.casefold()), Document(
        path, rank, int(copy[1]) if copy else 0)


def _index(root, check, only=None):
    groups = defaultdict(list)
    with os.scandir(root) as entries:
        for entry in entries:
            check()
            path = Path(entry.path)
            if path.suffix.casefold() not in DOCUMENTS or entry.name.startswith((".", "~")):
                continue
            key, doc = _document(path)
            if only is not None and key != only:
                continue
            info = _check_path(path)
            if getattr(info, "st_file_attributes", 0) & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM):
                continue
            if stat.S_ISREG(info.st_mode):
                groups[key].append(doc)
    return groups


def _latest(docs):
    ordered = sorted(docs, key=lambda d: (d.rank, d.serial, d.path.name), reverse=True)
    first = ordered[0]
    ambiguous = any((d.rank, d.serial) == (first.rank, first.serial) for d in ordered[1:])
    return first, ambiguous


def _hash(path, check):
    check()
    before = identity(path)
    digest = _digest(path, check)
    if before != identity(path):
        raise ValueError(f"읽는 동안 변경됨 · {path.name}")
    return digest


def _compare(key, sources, targets, dest, check):
    new, ambiguous = _latest(sources)
    old, tied = _latest(targets) if targets else (None, False)
    src, prev = new.path, old.path if old else None
    if ambiguous or tied:
        return Row(key, src, prev, "최신본 중복")
    if old and new.rank < old.rank:
        return Row(key, src, prev, "대상이 최신")
    if not src.stat().st_size:
        return Row(key, src, prev, "빈 파일")
    digest = _hash(src, check)
    if not old:
        return Row(key, src, None, "신규", dest / src.name, digest)
    baseline = _hash(prev, check)
    if digest == baseline:
        return Row(key, src, prev, "내용 동일")
    for doc in targets:
        if doc != old and doc.path.stat().st_size == src.stat().st_size and _hash(doc.path, check) == digest:
            return Row(key, src, prev, "이전 납품본과 동일")
    if new.rank > old.rank:
        return Row(key, src, prev, "새 버전", dest / src.name, digest, baseline)
    stem = COPY.sub("", src.stem)
    output = dest / f"{stem} [변경본 {old.serial+1:03d}]{src.suffix}"
    return Row(key, src, prev, "내용 변경", output, digest, baseline)


def _folders(source, dest):
    a, b = safe_directory(source), safe_directory(dest)
    if a == b or a.samefile(b):
        raise ValueError("작업 폴더와 납품 폴더가 같습니다.")
    return tuple(tuple(identity(p)[:2]) for p in (a, b))


def compare(source, dest, check, progress):
    source, dest = Path(source), Path(dest)
    folders = _folders(source, dest)
    sources, targets = _index(source, check), _index(dest, check)
    rows = []
    for i, key in enumerate(sorted(sources), 1):
        check()
        progress(f"비교 중  {i} / {len(sources)}   ·   {key[0]}")
        try:
            rows.append(_compare(key, sources[key], targets[key], dest, check))
        except (ValueError, OSError) as exc:
            rows.append(Row(key, sources[key][0].path, None, f"읽기 실패 · {exc}"))
    if _folders(source, dest) != folders:
        raise ValueError("폴더가 바뀌었습니다. 다시 비교하세요.")
    return folders, sorted(rows, key=lambda row: row.output is None)


def publish(row, folders, check):
    """Recompute this family at commit time, including content and folder identity."""
    if not row.output:
        raise ValueError("전송할 수 없는 항목입니다.")
    source, dest = row.source.parent, row.output.parent

    def validate():
        check()
        if _folders(source, dest) != folders:
            raise ValueError("폴더가 변경되었습니다. 다시 비교하세요.")
        sources = _index(source, check, row.key)[row.key]
        targets = _index(dest, check, row.key)[row.key]
        if not sources or _compare(row.key, sources, targets, dest, check) != row:
            raise ValueError("비교 후 변경되었습니다. 다시 비교하세요.")

    def verify(stage):
        if _hash(stage, check) != row.digest:
            raise ValueError("복사본 내용이 다릅니다.")
        validate()

    validate()
    transfer(row.source, row.output, "copy", check, lambda *_: None, before_publish=verify)


def send(rows, folders, cancel, progress):
    result = {}

    def check():
        if cancel.is_set():
            raise CancelledError

    for i, row in enumerate(rows, 1):
        try:
            check()
            progress(f"복사 및 검증 중  {i} / {len(rows)}   ·   {row.source.name}")
            publish(row, folders, check)
        except CancelledError:
            break
        except Exception as exc:
            result[row.key] = f"실패 · {exc}"
        else:
            result[row.key] = "복사 완료"
    return result
