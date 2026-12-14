"""Opt-in local search snapshots. One transaction per scan, no GUI thread I/O."""
from concurrent.futures import CancelledError
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, time
from unicodedata import normalize
import os
import re
import sqlite3
import stat

from pyquaddir_render import package, ordered_parts, slides, xml
from pyquaddir_search import search, details_row
from pyquaddir_xray_diff import is_reparse_or_symlink


FORMATS = {".pptx", ".xlsx", ".hwpx", ".docx", ".pdf", ".txt", ".md", ".csv"}
MAX_CHARS = 1_000_000
MAX_BYTES = 64 * 1024**2


def fold(s):
    return normalize("NFC", " ".join(s.split()).casefold())


def check(stop):
    if stop.is_set():
        raise CancelledError


def _text(node):
    return "".join(t.text or "" for t in node.iterfind(".//{*}t"))


def _parts(book, ext, stop):
    if ext == ".xlsx":
        shared = ([_text(s) for s in xml(book.read("xl/sharedStrings.xml"))]
                  if "xl/sharedStrings.xml" in book.namelist() else [])
        for sheet, part in ordered_parts(book, "xl/workbook.xml", "sheet", r"xl/worksheets/[^/]+\.xml"):
            check(stop)
            if sheet.get("state", "visible") != "visible":
                continue
            yield sheet.get("name", "")
            for row in xml(book.read(part)).iterfind(".//{*}sheetData/{*}row"):
                check(stop)
                if row.get("hidden") == "1":
                    continue
                for cell in row.iterfind("{*}c"):
                    value = cell.findtext("{*}v") or ""
                    if cell.get("t") == "s":
                        value = shared[int(value)]
                    elif cell.get("t") == "inlineStr":
                        value = _text(cell)
                    yield value
        return
    if ext == ".pptx":
        parts = slides(book)
    elif ext == ".hwpx":
        parts = sorted((p for p in book.namelist() if re.fullmatch(r"Contents/section\d+\.xml", p)),
                       key=lambda n: int(n[16:-4]))
    else:
        parts = ["word/document.xml"]
    for part in parts:
        check(stop)
        page = xml(book.read(part))
        for para in page.iterfind(".//{*}p"):
            yield _text(para)


def _extract(path, stop):
    if path.suffix.lower() == ".pdf":
        from PyQt6.QtPdf import QPdfDocument
        document = QPdfDocument(None)
        try:
            if document.load(str(path)) != QPdfDocument.Error.None_:
                raise ValueError("PDF 열기 실패")
            for page in range(document.pageCount()):
                check(stop)
                yield document.getAllText(page).text()
        finally:
            document.close()
        return
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("문서 크기 초과")
    if path.suffix.lower() in {".txt", ".md", ".csv"}:
        from pyquaddir_document_edit import _decode_text
        yield _decode_text(raw)[0]
        return
    with package(raw) as book:
        yield from _parts(book, path.suffix.lower(), stop)


def body(path, size, stamp, stop):
    if size > MAX_BYTES:
        return "", "크기 초과"
    try:
        info = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or is_reparse_or_symlink(path):
            return "", "읽기 실패"
        remaining = MAX_CHARS
        lines = []
        state = "완료"
        with closing(_extract(Path(path), stop)) as chunks:
            for chunk in chunks:
                check(stop)
                if not chunk.strip():
                    continue
                if remaining <= 0 or len(chunk) > remaining:
                    lines.append(chunk[:max(0, remaining)])
                    state = "일부만 읽음"
                    break
                lines.append(chunk)
                remaining -= len(chunk) + 1
        after = os.stat(path, follow_symlinks=False)
        if (after.st_size, after.st_mtime_ns) != (size, stamp):
            return "", "읽는 중 변경"
        value = fold(" ".join(lines))
        return value, state if value else "텍스트 없음"
    except CancelledError:
        raise
    except Exception:
        # A damaged or encrypted file must not keep its old searchable text.
        return "", "읽기 실패"


@dataclass(frozen=True)
class Project:
    root: str
    content: bool
    updated: float
    total: int
    indexed: int
    skipped: int
    errors: int
    identity: str


@contextmanager
def connect(db, write=False):
    if write:
        db.parent.mkdir(parents=True, exist_ok=True)
    uri = db.absolute().as_uri() + ("?mode=rwc" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as con:
        if write:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA secure_delete=ON")
            con.execute("BEGIN IMMEDIATE")
            con.execute("""CREATE TABLE IF NOT EXISTS projects
                (root TEXT PRIMARY KEY, content INTEGER, updated REAL, total INTEGER,
                 indexed INTEGER, skipped INTEGER, errors INTEGER, identity TEXT)""")
            con.execute("""CREATE TABLE IF NOT EXISTS files
                (id INTEGER PRIMARY KEY, root TEXT, path TEXT, name TEXT, size INTEGER,
                 stamp INTEGER, state TEXT, fingerprint TEXT, UNIQUE(root, path))""")
            con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS bodies USING fts5(filename, text, tokenize='trigram')")
            if sqlite3.sqlite_version_info >= (3, 42, 0):
                con.execute("INSERT INTO bodies(bodies,rank) VALUES('secure-delete',1)")
        yield con
        if write:
            con.commit()


def projects(db):
    if not db.exists():
        return []
    with connect(db) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='projects'").fetchone():
            return []
        return [Project(*row) for row in con.execute("SELECT * FROM projects ORDER BY root")]


def remove(db, root):
    with connect(db, True) as con:
        con.execute("DELETE FROM bodies WHERE rowid IN (SELECT id FROM files WHERE root=?)", (root,))
        con.execute("DELETE FROM files WHERE root=?", (root,))
        con.execute("DELETE FROM projects WHERE root=?", (root,))


def root_identity(folder):
    if not folder.is_dir() or any(is_reparse_or_symlink(p) for p in (folder, *folder.parents)):
        raise ValueError("폴더가 연결되어 있는지 확인하세요. 연결 지점은 색인하지 않습니다.")
    info = folder.stat()
    if not info.st_ino:
        raise ValueError("폴더 식별 정보를 확인할 수 없습니다.")
    return f"{info.st_dev}:{info.st_ino}:{getattr(info, 'st_birthtime_ns', 0)}"


def build(db, root, content, stop, emit, *, refresh=False, force=False):
    root = os.path.abspath(root)
    folder = Path(root)
    check(stop)
    identity = root_identity(folder)
    with os.scandir(root):
        pass
    with connect(db, True) as con:
        stored = con.execute("SELECT content,identity FROM projects WHERE root=?", (root,)).fetchone()
        if refresh and (stored is None or bool(stored[0]) != content):
            raise ValueError("등록 정보가 바뀌었습니다. 빠른 검색을 다시 여세요.")
        if refresh and stored[1] != identity:
            raise ValueError("같은 경로의 폴더가 교체되었습니다. 관리에서 폴더를 다시 등록하세요.")
        con.execute("CREATE TEMP TABLE seen (id INTEGER PRIMARY KEY)")
        total = indexed = skipped = errors = inaccessible = 0
        tick = 0

        def collect(message):
            nonlocal total, indexed, skipped, errors, tick, inaccessible
            rows, _, errors, _ = message
            for path, size, stamp in rows:
                check(stop)
                if monotonic() - tick > .15:
                    emit(f"색인 중   ·   파일 {total:,}개   ·   본문 {indexed:,}개")
                    tick = monotonic()
                supported = content and os.path.splitext(path)[1].lower() in FORMATS
                fingerprint = ""
                if supported:
                    try:
                        info = os.stat(path, follow_symlinks=False)
                        fingerprint = f"{info.st_dev}:{info.st_ino}:{info.st_ctime_ns}"
                    except OSError:
                        inaccessible += 1
                        continue
                old = con.execute("SELECT id,size,stamp,state,fingerprint FROM files WHERE root=? AND path=?",
                                  (root, path)).fetchone()
                if (old and not (force and supported) and old[1:3] == (size, stamp)
                        and old[4] == fingerprint and bool(old[3]) == supported
                        and old[3] not in ("읽기 실패", "읽는 중 변경")):
                    key, state = old[0], old[3]
                else:
                    if old:
                        con.execute("DELETE FROM bodies WHERE rowid=?", (old[0],))
                        con.execute("DELETE FROM files WHERE id=?", (old[0],))
                    value, state = body(path, size, stamp, stop) if supported else ("", "")
                    title = fold(os.path.basename(path))
                    key = con.execute("INSERT INTO files(root,path,name,size,stamp,state,fingerprint) VALUES(?,?,?,?,?,?,?)",
                                      (root, path, title, size, stamp, state, fingerprint)).lastrowid
                    con.execute("INSERT INTO bodies(rowid,filename,text) VALUES(?,?,?)", (key, title, value))
                con.execute("INSERT INTO seen VALUES(?)", (key,))
                total += 1
                indexed += state in ("완료", "일부만 읽음")
                skipped += bool(state) and state != "완료"

        search(root, [], {}, None, set(), stop, collect, indexing=True)
        check(stop)
        if root_identity(folder) != identity:
            raise ValueError("폴더가 교체되었습니다. 다시 등록하세요.")
        stale = "SELECT id FROM files WHERE root=? AND id NOT IN (SELECT id FROM seen)"
        con.execute(f"DELETE FROM bodies WHERE rowid IN ({stale})", (root,))
        con.execute(f"DELETE FROM files WHERE id IN ({stale})", (root,))
        project = Project(root, content, time(), total, indexed, skipped, errors + inaccessible, identity)
        con.execute("INSERT OR REPLACE INTO projects VALUES(?,?,?,?,?,?,?,?)", tuple(vars(project).values()))
        check(stop)
    return project


def lookup(db, project, query, mode, stop, emit):
    """Literal substring search. Short Korean terms use instr, not token boundaries."""
    term = fold(query)
    if not term and mode != "issues":
        return 0
    with connect(db) as con:
        con.set_progress_handler(lambda: int(stop.is_set()), 3000)
        check(stop)
        if (project.identity != root_identity(Path(project.root)) or
                not con.execute("SELECT 1 FROM projects WHERE root=? AND updated=?",
                                (project.root, project.updated)).fetchone()):
            raise ValueError("폴더나 색인이 변경되었습니다. 다시 갱신하세요.")
        args = [project.root]
        columns = "SELECT path,size,stamp,state "
        if mode == "issues":
            sql = columns + "FROM files WHERE root=? AND state NOT IN ('', '완료') AND instr(name,?)"
            args.append(term)
        elif len(term) >= 3:
            prefix = {"name": "filename:", "body": "text:", "both": ""}[mode]
            sql = columns + "FROM bodies CROSS JOIN files ON files.id=bodies.rowid WHERE root=? AND bodies MATCH ?"
            args.append(prefix + '"' + term.replace('"', '""') + '"')
        elif mode == "name" or not project.content:
            if mode == "body":
                return 0
            sql = columns + "FROM files WHERE root=? AND instr(name,?)"
            args.append(term)
        else:
            sql = columns + "FROM files JOIN bodies ON files.id=bodies.rowid WHERE root=? AND "
            sql += "(instr(name,?) OR instr(text,?))" if mode == "both" else "instr(text,?)"
            if mode == "both":
                args.append(term)
            args.append(term)
        batch = []
        count = 0
        for path, size, stamp, state in con.execute(sql, args):
            check(stop)
            batch.append((details_row(path, size, stamp / 1e9), state))
            count += 1
            if count == 1 or len(batch) >= 256:
                emit(batch)
                batch = []
        if batch:
            emit(batch)
        return count
