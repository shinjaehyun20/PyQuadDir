"""Local collections, version families, document comparison and reversible operations."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import os
import re
import tempfile

from pyquaddir_replace import Saved, _check_path, _segments, restore
from pyquaddir_document_edit import TEXT_EXTENSIONS

TRASH = ".pyquaddir-trash"
PRIVATE = {TRASH, ".pyquaddir-backups"}
VERSION = re.compile(r"(?i)(?<![a-z])v(\d+(?:\.\d+){0,4})(?![a-z\d])")
SUFFIX = re.compile(r"(?i)(?:[ _.-]*(?:최종(?:본)?|교정본?|수정본?|검토본?|final|rev\d*|20\d{6}|\d{6}|\(\d+\)))+$")


def path_key(path):
    return os.path.normcase(os.path.abspath(path))


def version(path):
    stem = Path(path).stem
    tokens = list(VERSION.finditer(stem))
    match = tokens[-1] if tokens else None
    key = tuple(int(n) for n in match[1].split(".")) if match else ()
    title = (stem[:match.start()] + stem[match.end():]) if match else stem
    title = SUFFIX.sub("", title).strip(" ._-") or stem
    return title, key, match


def next_name(path):
    path = Path(path)
    _, _, match = version(path)
    if not match:
        return path.stem + "_v0.01" + path.suffix
    last = match[1].split(".")[-1]
    return (path.stem[:match.end()-len(last)] + str(int(last)+1).zfill(len(last))
            + path.stem[match.end():] + path.suffix)


@dataclass(frozen=True)
class Revision:
    path: Path
    number: tuple
    time: int
    size: int

    def marker(self):
        return [str(self.path), self.time, self.size]


def families(folder, stop, hidden=False):
    groups = defaultdict(list)
    with os.scandir(folder) as entries:
        for entry in entries:
            if stop.is_set():
                return {}
            if not entry.is_file(follow_symlinks=False) or entry.name.startswith("~$"):
                continue
            info = entry.stat(follow_symlinks=False)
            if not hidden and (entry.name.startswith(".") or getattr(info, "st_file_attributes", 0) & 2):
                continue
            path = Path(entry.path)
            title, key, _ = version(path)
            groups[(title.casefold(), path.suffix.lower())].append(Revision(path, key, info.st_mtime_ns, info.st_size))
    return {name: sorted(rows, key=lambda r: (r.number, r.time, r.path.name), reverse=True)
            for name, rows in sorted(groups.items()) if len(rows) > 1 or rows[0].number or
            SUFFIX.search(rows[0].path.stem)}


def units(path):
    path = Path(path)
    suffix = path.suffix.lower()
    raw, doc, values, labels, _, _ = _segments(path)
    if suffix in {".xlsx", ".xlsm"}:
        from pyquaddir_render import package, xml, ordered_parts
        from pyquaddir_sheets import workbook
        sheets = workbook(raw)
        if any(s.clipped for s in sheets):
            raise ValueError("표시 범위를 넘는 시트가 있어 전체 비교할 수 없습니다.")
        data = {labels[k]: v for k, v in values.items()}
        with package(raw) as book:
            for node, part in ordered_parts(book, "xl/workbook.xml", "sheet", r"xl/worksheets/[^/]+\.xml"):
                if node.get("state", "visible") == "visible":
                    for cell in xml(book.read(part)).iterfind(".//{*}sheetData/{*}row/{*}c"):
                        formula = cell.find("{*}f")
                        if formula is not None:
                            key = node.get("name", "Sheet") + " · " + cell.get("r", "")
                            data[key] = "=" + (formula.text or "") + "  →  " + data.get(key, "")
        return data
    if doc and doc.kind in TEXT_EXTENSIONS:
        return [(f"{i}행", line) for i, line in enumerate(values[0].split("\n"), 1)]
    if suffix == ".pptx":
        from pyquaddir_render import slide_outline
        return [(f"슬라이드 {i}", text) for i, text in enumerate(slide_outline(raw, limit=None), 1)]
    if suffix == ".hwp":
        return [(labels[k], v) for k, v in values.items()]
    return [(f"문단 {i}", t) for i, t in enumerate(doc.preview.split("\n"), 1)]


def compare(left, right, stop):
    a = units(left)
    if stop.is_set():
        return 0, 0, []
    b = units(right)
    if type(a) is not type(b):
        raise ValueError("표 계산 문서는 같은 유형의 파일과 비교하세요.")
    changes = []
    def append(old, new):
        if len(changes) >= 10000:
            raise ValueError("차이가 1만 건을 넘습니다. 더 작은 문서로 비교하세요.")
        changes.append(("추가" if old is None else "삭제" if new is None else "수정",
                        *(old or ("", "")), *(new or ("", ""))))
    if isinstance(a, dict):
        for key in dict.fromkeys([*a, *b]):
            if stop.is_set():
                break
            if a.get(key) != b.get(key):
                append((key, a[key]) if key in a else None, (key, b[key]) if key in b else None)
    else:
        if max(len(a), len(b)) > 100000:
            raise ValueError("10만 줄까지 비교할 수 있습니다.")
        diff = SequenceMatcher(None, [t for _, t in a], [t for _, t in b])
        for action, x, y, u, v in diff.get_opcodes():
            if stop.is_set():
                break
            if action != "equal":
                for i in range(max(y-x, v-u)):
                    append(a[x+i] if x+i < y else None, b[u+i] if u+i < v else None)
    return len(a), len(b), changes


def identity(path):
    info = _check_path(Path(path))
    if not info.st_ino:
        raise ValueError("파일을 식별할 수 없습니다.")
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def vacant(path):
    if os.path.lexists(path):
        raise FileExistsError(f"이미 존재합니다 · {path}")


def move_new(src, dest):
    vacant(dest)
    os.rename(src, dest)


def restore_record(record):
    if record.get("done"):
        raise ValueError("이미 복구한 작업입니다.")
    if record["kind"] not in ("내용", "휴지통", "이름"):
        raise ValueError("알 수 없는 복구 유형입니다.")
    if record["kind"] == "내용":
        path, backup = Path(record["path"]), Path(record["backup"])
        if backup.parent != path.parent / ".pyquaddir-backups" or not backup.name.startswith(path.name + "."):
            raise ValueError("백업 위치가 올바르지 않습니다.")
        _check_path(backup.parent)
        _check_path(backup)
        restore(Saved(path, path, backup, bytes.fromhex(record["before"]), bytes.fromhex(record["after"])))
        return
    pairs = []
    for old, new, stamp in record["pairs"]:
        a, b = Path(old), Path(new)
        if not a.is_absolute() or not b.is_absolute() or ".." in a.parts + b.parts:
            raise ValueError("복구 경로를 확인하세요.")
        if identity(b) != stamp:
            raise ValueError(f"변경 후 다른 파일이 되었습니다 · {b}")
        if record["kind"] == "휴지통":
            if b.parent.parent != a.parent / TRASH or b.name != a.name:
                raise ValueError("보관 위치가 다릅니다.")
            _check_path(b.parent.parent)
            _check_path(b.parent)
            move_new(b, a)
            try:
                b.parent.rmdir()
            except OSError:
                pass
            return
        if a.parent != b.parent:
            raise ValueError("이름 변경의 원래 폴더가 다릅니다.")
        pairs.append((str(b), str(a)))
    from pyquaddir_addons import _execute_two_phase_atomic_renames
    ok, errors = _execute_two_phase_atomic_renames(list(reversed(pairs)))
    if not ok:
        raise ValueError("\n".join(errors))


class Store:
    """One per application profile. Only the GUI thread publishes snapshots."""
    def __init__(self, directory):
        self.path = Path(directory) / "file-work.json"
        self.data = dict(baskets={"기본": []}, current="기본", tags={}, marks={}, searches={},
                         recent=[], used={}, positions={}, pages={}, history=[], delivery={})
        self.previous = None
        if self.path.is_file():
            raw = self.path.read_bytes()
            saved = json.loads(raw)
            if not isinstance(saved, dict) or any(k in saved and type(saved[k]) != type(v)
                                                 for k, v in self.data.items()):
                raise ValueError("파일 작업 설정을 읽을 수 없습니다.")
            self.data.update(saved)
            self.previous = sha256(raw).digest()
        if self.data["current"] not in self.data["baskets"]:
            self.data["current"] = "기본"
            self.data["baskets"].setdefault("기본", [])

    def save(self):
        raw = json.dumps(self.data, ensure_ascii=False, indent=1).encode()
        digest = sha256(raw).digest()
        if digest == self.previous:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".filework-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            if (sha256(self.path.read_bytes()).digest() if self.path.exists() else None) != self.previous:
                raise ValueError("다른 창에서 작업 설정이 변경되었습니다. 다시 시작하세요.")
            os.replace(name, self.path)
            self.previous = digest
        finally:
            Path(name).unlink(missing_ok=True)

    def add(self, paths):
        rows = self.data["baskets"][self.data["current"]]
        old = len(rows)
        seen = set(map(path_key, rows))
        for path in paths:
            if path_key(path) not in seen:
                rows.append(str(path))
                seen.add(path_key(path))
        self.save()
        return len(rows)-old

    def record(self, kind, **fields):
        row = dict(kind=kind, time=datetime.now().isoformat(sep=" ", timespec="seconds"),
                   id=uuid4().hex, **fields)
        self.data["history"].insert(0, row)
        try:
            self.save()
        except Exception:
            self.data["history"].remove(row)
            raise
        return row

    def trash(self, path):
        path = Path(path).absolute()
        if not path.name or any(p.lower() in PRIVATE for p in path.parts):
            raise ValueError("루트 또는 보관 경로는 옮길 수 없습니다.")
        stamp = identity(path)
        base = path.parent / TRASH
        base.mkdir(exist_ok=True)
        _check_path(base)
        dest = base / uuid4().hex / path.name
        dest.parent.mkdir()
        try:
            if identity(path) != stamp:
                raise ValueError("항목이 변경되었습니다.")
            move_new(path, dest)
            try:
                return self.record("휴지통", pairs=[[str(path), str(dest), stamp]])
            except Exception:
                move_new(dest, path)
                raise
        except Exception:
            if not os.path.lexists(dest):
                dest.parent.rmdir()
            raise

    def content(self, saved):
        if saved.backup:
            return self.record("내용", path=str(saved.path), backup=str(saved.backup),
                               before=saved.before.hex(), after=saved.after.hex())

    def rename(self, pairs, batch_id=None):
        rows = [[str(a), str(b), identity(b)] for a, b in pairs]
        return self.record("이름", pairs=rows, batch=batch_id)

    def finish(self, record):
        record["done"] = True
        self.save()


def check_move_unlocked(path) -> None:
    """이동 직전 Windows DELETE 권한으로 파일 잠금 여부를 확인해 복사본 잔재를 차단한다."""
    if os.name != "nt":
        return
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        return
    try:
        import pywintypes
        import win32file
    except ImportError:
        return
    handle = None
    try:
        handle = win32file.CreateFile(
            str(p),
            0x00010000,  # DELETE
            win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE | win32file.FILE_SHARE_DELETE,
            None,
            win32file.OPEN_EXISTING,
            0,
            None,
        )
    except pywintypes.error as exc:
        winerr = getattr(exc, "winerror", None)
        if winerr in (32, 33):
            raise PermissionError(13, "다른 프로세스가 파일을 사용 중입니다.", str(p), winerr) from exc
    finally:
        if handle is not None:
            win32file.CloseHandle(handle)


def format_transfer_error(name: str, mode: str, exc) -> str:
    """파일 이동/복사 예외를 사용자가 바로 조치할 수 있는 안내 문구로 변환한다."""
    action_kr = "이동" if mode == "move" else "복사"
    lock_tokens = (
        "WinError 32",
        "WinError 33",
        "다른 프로세스가 파일을 사용 중",
        "being used by another process",
        "sharing violation",
    )
    if isinstance(exc, BaseException):
        winerr = getattr(exc, "winerror", None)
        msg = str(exc)
        if winerr in (32, 33) or any(tok in msg for tok in lock_tokens):
            return f"'{name}' {action_kr} 불가: 다른 프로그램에서 열려 있어 잠겨 있습니다. 파일을 닫은 뒤 다시 시도하세요."
        if winerr == 5 or isinstance(exc, PermissionError):
            return f"'{name}' {action_kr} 불가: 접근 권한이 없거나 파일이 사용 중입니다. ({msg})"
        return f"'{name}' {action_kr} 실패: {msg}"
    msg = str(exc)
    if any(tok in msg for tok in lock_tokens):
        return f"'{name}' {action_kr} 불가: 다른 프로그램에서 열려 있어 잠겨 있습니다. 파일을 닫은 뒤 다시 시도하세요."
    return f"'{name}' {action_kr} 실패: {msg}"


GOOGLE_SHORTCUT_EXTENSIONS = frozenset({".gsheet", ".gdoc", ".gslides"})


def favorite_kind(fav: dict) -> str:
    """즐겨찾기 항목의 종류('folder' | 'gsheet' | 'url')를 반환한다."""
    explicit = str(fav.get("kind") or "").strip().lower()
    if explicit in ("url", "gsheet", "folder"):
        return explicit
    raw = str(fav.get("path") or "").strip()
    low = raw.lower()
    if low.startswith(("https://", "http://")):
        return "url"
    if low.endswith((".gsheet", ".gdoc", ".gslides")):
        return "gsheet"
    return "folder"


def parse_favorite_target(raw: str) -> tuple[str, str, str]:
    """사용자 입력을 (kind, normalized_target, default_name)으로 검증·정규화한다."""
    from urllib.parse import urlparse

    text = str(raw or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1].strip()
    if not text:
        raise ValueError("유효한 폴더 경로, Google 시트(.gsheet) 파일 또는 https:// URL이 아닙니다.")

    low = text.lower()
    if low.startswith(("https://", "http://")):
        parsed = urlparse(text)
        if not parsed.netloc:
            raise ValueError("유효한 폴더 경로, Google 시트(.gsheet) 파일 또는 https:// URL이 아닙니다.")
        if "docs.google.com/spreadsheets" in low:
            default_name = "Google 시트"
        elif "docs.google.com/document" in low:
            default_name = "Google 문서"
        elif "docs.google.com/presentation" in low:
            default_name = "Google 프레젠테이션"
        else:
            default_name = parsed.netloc
        return "url", text, default_name

    p = Path(os.path.normpath(os.path.abspath(text)))
    if p.suffix.lower() in GOOGLE_SHORTCUT_EXTENSIONS and p.is_file():
        return "gsheet", str(p), p.stem
    if p.is_dir():
        return "folder", str(p), p.name or str(p)
    raise ValueError("유효한 폴더 경로, Google 시트(.gsheet) 파일 또는 https:// URL이 아닙니다.")


def resolve_gsheet_url(path) -> str | None:
    """Google Drive 바로가기 파일(.gsheet/.gdoc/.gslides)에서 웹 URL을 추출한다."""
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None

    direct_url = data.get("url")
    if isinstance(direct_url, str) and direct_url.strip().lower().startswith(("https://", "http://")):
        return direct_url.strip()

    doc_id = data.get("doc_id") or data.get("resource_id")
    if not isinstance(doc_id, str) or not doc_id.strip():
        return None
    clean_id = doc_id.strip()
    for prefix in ("spreadsheet:", "document:", "presentation:"):
        if clean_id.lower().startswith(prefix):
            clean_id = clean_id[len(prefix):].strip()
            break
    if not clean_id:
        return None

    ext = p.suffix.lower()
    if ext == ".gdoc":
        return f"https://docs.google.com/document/d/{clean_id}/edit"
    if ext == ".gslides":
        return f"https://docs.google.com/presentation/d/{clean_id}/edit"
    return f"https://docs.google.com/spreadsheets/d/{clean_id}/edit"


def _volume_root(path: str) -> str:
    return os.path.splitdrive(os.path.abspath(str(path)))[0].upper()


def same_volume_paths(src_paths, dst_dir: str) -> bool:
    """모든 원본 경로와 대상 폴더가 같은 드라이브/UNC 볼륨이면 True."""
    if not src_paths or not dst_dir:
        return False
    dst_vol = _volume_root(dst_dir)
    if not dst_vol:
        return False
    for raw in src_paths:
        if not raw:
            return False
        if _volume_root(str(raw)) != dst_vol:
            return False
    return True


def resolve_tab_drop_action(
    src_paths,
    dst_dir: str,
    *,
    ctrl_pressed: bool = False,
    shift_pressed: bool = False,
) -> str:
    """탭 헤더 드롭 시 기본 동작('move' 또는 'copy')을 판별한다."""
    if ctrl_pressed:
        return "copy"
    if shift_pressed:
        return "move"
    return "move" if same_volume_paths(src_paths, dst_dir) else "copy"


def validate_sibling_tab_target(
    src_paths,
    dst_dir: str,
    *,
    is_active: bool = False,
    is_folder_tab: bool = True,
    mode: str = "move",
) -> tuple[bool, str]:
    """같은 패널 내 형제 탭 대상의 유효성을 5대 게이트로 검증한다."""
    if is_active:
        return False, "현재 열려 있는 탭입니다"
    if not is_folder_tab or not dst_dir or not os.path.isdir(dst_dir):
        return False, "폴더 탭이 아닙니다"
    clean_srcs = [str(p) for p in (src_paths or ()) if p]
    if not clean_srcs:
        return False, "전송할 항목이 없습니다"

    try:
        dst_real = os.path.normcase(os.path.realpath(dst_dir))
    except OSError:
        return False, "대상 폴더에 접근할 수 없습니다"

    all_same_parent = True
    for src in clean_srcs:
        try:
            src_real = os.path.normcase(os.path.realpath(src))
            src_parent = os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(src))))
        except OSError:
            all_same_parent = False
            continue

        if src_parent != dst_real:
            all_same_parent = False

        if os.path.isdir(src):
            try:
                if os.path.commonpath([src_real, dst_real]) == src_real:
                    return False, "폴더를 자기 자신이나 하위 폴더로 옮길 수 없습니다"
            except ValueError:
                pass

        if Path(src).suffix.lower() in GOOGLE_SHORTCUT_EXTENSIONS and not same_volume_paths([src], dst_dir):
            return False, "Google 문서 바로가기 파일은 다른 드라이브로 복사·이동할 수 없습니다"

    if mode == "move" and all_same_parent:
        return False, "이미 같은 폴더입니다"
    return True, ""


def format_sibling_tab_labels(items) -> list[tuple[str, str]]:
    """(1-based 탭 번호, 경로) 시퀀스를 중복 없는 표시 라벨 목록으로 변환한다."""
    parsed: list[tuple[int, str, str, str]] = []
    for tab_num, raw_path in items:
        path = str(raw_path)
        p = Path(path)
        name = p.name or path
        parent_name = p.parent.name if p.parent and p.parent != p else ""
        parent_disp = f"{parent_name}/{name}" if parent_name else name
        parsed.append((int(tab_num), path, name, parent_disp))

    name_counts: dict[str, int] = {}
    parent_counts: dict[str, int] = {}
    for _, _, name, parent_disp in parsed:
        nk = os.path.normcase(name)
        pk = os.path.normcase(parent_disp)
        name_counts[nk] = name_counts.get(nk, 0) + 1
        parent_counts[pk] = parent_counts.get(pk, 0) + 1

    result: list[tuple[str, str]] = []
    for tab_num, path, name, parent_disp in parsed:
        if name_counts[os.path.normcase(name)] > 1:
            if parent_counts[os.path.normcase(parent_disp)] > 1:
                display = path
            else:
                display = parent_disp
        else:
            display = name
        label = f"탭 {tab_num} · {display}".replace("&", "&&")
        result.append((label, path))
    return result
