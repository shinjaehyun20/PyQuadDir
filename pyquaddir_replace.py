"""Find, review, and apply exact occurrences in file snapshots or an open draft."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os
import re
import shutil
import stat
import tempfile

from pyquaddir_document_edit import EditableDocument, OFFICE_EXTENSIONS, TEXT_EXTENSIONS, _extension
from pyquaddir_sheets import letters, workbook, updated_workbook

SUPPORTED = TEXT_EXTENSIONS | OFFICE_EXTENSIONS | {".xlsx", ".xlsm", ".hwp"}
BACKUPS = ".pyquaddir-backups"


@dataclass(frozen=True)
class Query:
    find: str
    replace: str = ""
    case: bool = False
    regex: bool = False


class Matcher:
    def __init__(self, query):
        self.query = query
        if not query.find:
            raise ValueError("찾을 내용을 입력하세요.")
        if not query.regex:
            self.pattern = re.compile(re.escape(query.find), 0 if query.case else re.I)
            return
        from PyQt6.QtCore import QRegularExpression as Regex
        options = Regex.PatternOption.UseUnicodePropertiesOption
        if not query.case:
            options |= Regex.PatternOption.CaseInsensitiveOption
        self.pattern = Regex(query.find, options)
        if not self.pattern.isValid():
            raise ValueError("정규식 오류 · " + self.pattern.errorString())
        for name in re.findall(r"\\(\\|[1-9]\d?)", query.replace):
            if name != "\\" and int(name) > self.pattern.captureCount():
                raise ValueError("바꿀 내용의 그룹 번호를 확인하세요.")

    def matches(self, text):
        if not self.query.regex:
            for m in self.pattern.finditer(text):
                yield m.start(), m.end(), self.query.replace
            return
        # Qt offsets use UTF-16 code units. Convert monotonically for emoji.
        matches = self.pattern.globalMatch(text)
        pos = units = 0
        while matches.hasNext():
            m = matches.next()
            if not m.capturedLength():
                raise ValueError("길이가 0인 검색 결과가 있습니다. 정규식을 좁혀 주세요.")
            while units < m.capturedStart():
                units += 1 + (ord(text[pos]) > 65535)
                pos += 1
            start = pos
            pos += len(m.captured())
            units = m.capturedEnd()
            value = re.sub(r"\\(\\|[1-9]\d?)",
                           lambda x: "\\" if x[1] == "\\" else m.captured(int(x[1])), self.query.replace)
            yield start, pos, value
        if not matches.isValid():
            raise ValueError("정규식을 처리할 수 없습니다. 더 단순한 식을 사용하세요.")


@dataclass(frozen=True)
class Hit:
    key: object
    start: int
    end: int
    label: str
    left: str
    old: str
    new: str
    right: str
    reason: str = ""


@dataclass
class Result:
    path: Path
    digest: bytes
    hits: list
    note: str = ""


@dataclass(frozen=True)
class Saved:
    path: Path
    output: Path
    backup: Path | None
    before: bytes
    after: bytes


def _check_path(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in (0xA000000C, 0xA0000003):
        raise ValueError("바로가기와 연결 경로는 건너뜁니다.")
    return info


def candidates(roots, recursive, stop):
    """Return (path, error) pairs. Avoid junctions, backup and metadata directories."""
    seen = set()
    stack = [(Path(root).absolute(), True) for root in reversed(roots)]
    while stack and not stop.is_set():
        path, root = stack.pop()
        try:
            if path in seen or any(part.casefold() in (BACKUPS, ".pyquaddir-trash") for part in path.parts):
                continue
            seen.add(path)
            mode = _check_path(path).st_mode
            if stat.S_ISDIR(mode):
                if not (root or recursive) or path.name in {".git", ".svn", ".hg"}:
                    continue
                with os.scandir(path) as entries:
                    for entry in entries:
                        if stop.is_set():
                            return
                        if not entry.name.startswith(("~$", ".~lock.", ".pyquaddir-")):
                            stack.append((Path(entry.path), False))
            elif stat.S_ISREG(mode) and _extension(path) in SUPPORTED:
                yield path, ""
            elif root:
                yield path, "지원하지 않는 파일 형식입니다."
        except OSError as exc:
            yield path, str(exc)


def _source(path):
    info = _check_path(path)
    kind = _extension(path)
    if kind not in SUPPORTED or not stat.S_ISREG(info.st_mode):
        raise ValueError("지원하지 않는 파일입니다.")
    limit = 4 if kind in TEXT_EXTENSIONS else 16 if kind == ".hwp" else 64
    if info.st_size > limit * 1024**2:
        raise ValueError(f"{limit} MB를 초과합니다.")
    with path.open("rb") as stream:
        raw = stream.read(limit * 1024**2 + 1)
    if len(raw) > limit * 1024**2:
        raise ValueError("읽는 동안 크기가 바뀌었습니다.")
    return raw


def _segments(path, draft=None):
    kind = _extension(path)
    values, labels, locked = {}, {}, {}
    if kind in TEXT_EXTENSIONS | OFFICE_EXTENSIONS:
        _check_path(path)
        doc, changes = draft if draft else (EditableDocument(path), {})
        for index, node in enumerate(doc.segments):
            values[index] = changes.get(index, node.text)
            labels[index] = node.label
        note = "저장 시 기존 표지 미리보기 그림 제거" if doc.thumbnails else ""
        return doc.original, doc, values, labels, locked, note
    raw = _source(path)
    if kind == ".hwp":
        import olefile
        from pyquaddir_hwp_preview import legacy_runs
        with olefile.OleFileIO(BytesIO(raw)) as book:
            values = legacy_runs(book)[0]
        for number, key in enumerate(values, 1):
            labels[key] = f"구역 {int(key[0][1][7:])+1} · 문구 {number}"
        return raw, None, values, labels, locked, "한글 5 · 저장 시 표지 미리보기 제거 · 복합 문단은 같은 길이만 지원"
    sheets = workbook(raw)
    for sheet in sheets:
        for (row, col), (display, style, address, value) in sheet.cells.items():
            ref = letters(col) + str(row)
            key = sheet.part, ref
            values[key] = value if address else display
            labels[key] = f"{sheet.title} · {ref}"
            if not address or kind == ".xlsm":
                locked[key] = "수식·보호·특수 셀 또는 매크로 문서는 읽기 전용입니다."
    note = "표시 범위를 넘는 셀이 있습니다." if any(s.clipped for s in sheets) else ""
    return raw, None, values, labels, locked, note


def inspect_file(path, matcher, draft=None, stop=None):
    path = Path(path)
    raw, doc, values, labels, locked, note = _segments(path, draft)
    hits = []
    budget = 8 * 1024**2

    def collect(key, text, reason="", boundaries=None):
        nonlocal budget
        line = 1
        last = 0
        previous = -1
        for a, b, new in matcher.matches(text):
            if boundaries is not None:
                from bisect import bisect_right
                i = bisect_right(boundaries, a)
                if i == len(boundaries) or boundaries[i] >= b:
                    continue
            budget -= b - a + len(new)
            if len(hits) >= 10000 or budget < 0:
                raise ValueError("검색 결과가 너무 많습니다. 범위를 좁혀 주세요.")
            label = labels[key]
            if doc and doc.kind in TEXT_EXTENSIONS:
                line += text.count("\n", last, a)
                previous = max(previous, text.rfind("\n", last, a))
                last = a
                label = f"{line}행 · {a-previous}열"
            warning = reason
            if doc and doc.kind in TEXT_EXTENSIONS:
                try:
                    new.encode(doc.encoding)
                except UnicodeEncodeError:
                    warning = f"{doc.encoding}으로 저장할 수 없는 문자가 있습니다."
            if not warning and path.suffix.lower() == ".hwp" and new and (
                    not new.isprintable() or any(ord(c) > 65535 for c in new)):
                warning = "이 문구는 한글 5 본문에서 지원하지 않습니다."
            hits.append(Hit(key, a, b, label, text[max(0, a-55):a], text[a:b],
                            new, text[b:b+55], warning))

    for key, text in values.items():
        if stop and stop.is_set():
            break
        collect(key, text, locked.get(key, ""))
    if doc and doc.kind in OFFICE_EXTENSIONS and not matcher.query.regex:
        # Detect literal matches split across style runs, without merging formatting.
        groups = defaultdict(list)
        for i, node in enumerate(doc.segments):
            groups[node.part, node.label.rsplit(" · ", 1)[0]].append(i)
        for indices in groups.values():
            if len(indices) < 2:
                continue
            boundaries, joined = [], []
            length = 0
            for j, i in enumerate(indices):
                if j:
                    prev = doc.segments[indices[j-1]]
                    if prev.layout_offset + len(prev.text) != doc.segments[i].layout_offset:
                        joined.append("\n")
                        length += 1
                    boundaries.append(length)
                joined.append(values[i])
                length += len(values[i])
            collect(indices[0], "".join(joined), "서식 구간에 걸친 문구는 연결 앱에서 수정하세요.", boundaries)
    return Result(path, sha256(raw).digest(), hits, note)


def edited_values(values, hits):
    by_key = defaultdict(list)
    for hit in hits:
        if hit.reason:
            raise ValueError(hit.reason)
        by_key[hit.key].append(hit)
    edits = {}
    for key, group in by_key.items():
        text, chunks, cursor = values[key], [], 0
        for h in sorted(group, key=lambda x: x.start):
            if h.start < cursor or text[h.start:h.end] != h.old:
                raise ValueError("선택한 위치가 바뀌었습니다. 다시 검색하세요.")
            chunks.extend((text[cursor:h.start], h.new))
            cursor = h.end
        chunks.append(text[cursor:])
        changed = "".join(chunks)
        if text != changed:
            edits[key] = changed
    if not edits:
        raise ValueError("바뀌는 내용이 없습니다.")
    return edits


def _copy(source, dest):
    if os.name == "nt":
        from win32file import CopyFile
        CopyFile(str(source), str(dest), True)
    else:
        with source.open("rb") as src, dest.open("xb") as out:
            shutil.copyfileobj(src, out)


def _verify(path, expected):
    if sha256(_source(path)).digest() != expected:
        raise ValueError("파일이 변경되었습니다. 다시 검색하세요.")


def _publish_copy(stage, path):
    for i in range(1, 10000):
        extra = "_수정" if i == 1 else f"_수정_{i}"
        dest = path.with_stem(path.stem + extra) if path.suffix else path.with_name("사본" + extra + path.name)
        try:
            if os.name == "nt":
                os.rename(stage, dest)
            else:
                os.link(stage, dest)
            return dest
        except FileExistsError:
            continue
    raise ValueError("사용 가능한 사본 이름이 없습니다.")


def apply_file(result, hits, overwrite=False):
    path = result.path
    _verify(path, result.digest)
    raw, doc, values, _, locked, _ = _segments(path)
    if sha256(raw).digest() != result.digest:
        raise ValueError("검색 후 원본이 바뀌었습니다.")
    if any(h.key in locked for h in hits):
        raise ValueError("읽기 전용 항목입니다.")
    edits = edited_values(values, hits)
    if overwrite and path.stat().st_nlink > 1:
        raise ValueError("하드 링크가 있는 파일은 사본으로 저장하세요.")
    with tempfile.TemporaryDirectory(prefix=".pyquaddir-", dir=path.parent) as tmp:
        stage = Path(tmp) / path.name
        _copy(path, stage)
        _verify(stage, result.digest)
        mode = stage.stat().st_mode
        if not mode & stat.S_IWRITE:
            if overwrite:
                raise ValueError("읽기 전용 파일입니다. 사본으로 저장하세요.")
            stage.chmod(mode | stat.S_IWRITE)
        if path.suffix.lower() == ".hwp":
            from pyquaddir_hwp_preview import edit_legacy_stage
            edit_legacy_stage(stage, edits)
        else:
            data = doc._encoded(edits) if doc else updated_workbook(raw, edits)
            with stage.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if doc:
                check = EditableDocument(stage)
                if (len(check.segments) != len(values) or
                        any(check.segments[k].text != edits.get(k, v) for k, v in values.items())):
                    raise ValueError("저장한 문구를 확인하지 못했습니다.")
        digest = sha256(_source(stage)).digest()
        if digest == result.digest:
            raise ValueError("바뀌는 내용이 없습니다.")
        backup = None
        if overwrite:
            folder = path.parent / BACKUPS
            folder.mkdir(exist_ok=True)
            _check_path(folder)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = folder / (path.name + "." + stamp + ".bak")
            _copy(path, backup)
            if sha256(backup.read_bytes()).digest() != result.digest:
                raise ValueError("백업이 원본과 다릅니다. 저장을 중단했습니다.")
        _verify(path, result.digest)
        if overwrite:
            os.replace(stage, path)
            dest = path
        else:
            dest = _publish_copy(stage, path)
        return Saved(path, dest, backup, result.digest, digest)


def restore(saved):
    if not saved.backup:
        raise ValueError("사본 저장은 원본을 바꾸지 않습니다.")
    _verify(saved.path, saved.after)
    with tempfile.TemporaryDirectory(prefix=".pyquaddir-", dir=saved.path.parent) as tmp:
        stage = Path(tmp) / saved.path.name
        _copy(saved.backup, stage)
        _verify(stage, saved.before)
        _verify(saved.path, saved.after)
        os.replace(stage, saved.path)
    _verify(saved.path, saved.before)
