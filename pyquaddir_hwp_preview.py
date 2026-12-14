"""Preview HWP 5 and edit body phrases in a private Windows copy."""

import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import zlib

# HWP 5 FileHeader (Hancom file format specification, table 3).
_PROTECTED = sum(1 << bit for bit in (1, 2, 4, 8, 10, 13))
_FILE_LIMIT = 16 * 1024 * 1024
_BODY_LIMIT = 32 * 1024 * 1024


def _protected(header):
    flags = int.from_bytes(header[36:40], "little")
    copy_restricted = int.from_bytes(header[40:44], "little") & 2
    return bool(flags & _PROTECTED or copy_restricted)

def legacy_preview(path):
    try:
        import olefile
    except ImportError:
        return "HWP 미리 보기 구성 요소가 없습니다. 연결 앱에서 문서를 열 수 있습니다."
    try:
        with olefile.OleFileIO(str(path)) as package:
            if not package.exists("FileHeader") or package.get_size("FileHeader") > 4096:
                return "이 HWP 문서의 형식은 미리 보기를 지원하지 않습니다."
            header = package.openstream("FileHeader").read()
            if not header.startswith(b"HWP Document File") or len(header) < 40:
                return "이 HWP 문서의 형식은 미리 보기를 지원하지 않습니다."
            if _protected(header):
                return "보호된 문서입니다. 연결 앱에서 열 수 있습니다."
            if not package.exists("PrvText") or not 0 < package.get_size("PrvText") <= 1024 * 1024:
                return "저장된 본문 미리 보기가 없습니다. 연결 앱에서 문서를 열 수 있습니다."
            preview = package.openstream("PrvText").read(24000).decode("utf-16-le", errors="replace")
            return "문서에 저장된 미리 보기\n\n" + preview.lstrip("\ufeff").rstrip("\0")
    except (OSError, ValueError, TypeError):
        return "이 HWP 문서의 미리 보기를 읽을 수 없습니다. 연결 앱에서 열 수 있습니다."


def cover_image(path):
    """Use only the HWP application's stored preview of an unrestricted file."""
    import olefile
    try:
        with olefile.OleFileIO(str(path)) as book:
            header = book.openstream("FileHeader").read(48)
            if (len(header) >= 40 and header.startswith(b"HWP Document File") and not _protected(header)
                    and book.exists("PrvImage") and book.get_size("PrvImage") < 4 * 1024**2):
                return book.openstream("PrvImage").read()
    except (OSError, ValueError, TypeError):
        pass
    return b""


def _section_content(raw, compressed, remaining):
    if not compressed:
        if len(raw) > remaining:
            raise ValueError("본문이 편집 가능한 크기를 초과합니다.")
        return raw, False
    decoder = zlib.decompressobj(-15)
    try:
        body = decoder.decompress(raw, remaining + 1)
    except zlib.error as exc:
        raise ValueError("구역 압축을 확인할 수 없습니다.") from exc
    if not decoder.eof or len(body) > remaining:
        raise ValueError("편집 가능한 구역 크기 또는 형식을 초과합니다.")
    trailer = decoder.unused_data
    if trailer and trailer != struct.pack("<II", zlib.crc32(body), len(body)):
        raise ValueError("구역의 압축 검사값을 확인할 수 없습니다.")
    return body, bool(trailer)


def _records(body):
    pos = 0
    while pos < len(body):
        start = pos
        if pos + 4 > len(body):
            raise ValueError("본문 레코드 길이가 올바르지 않습니다.")
        header, = struct.unpack_from("<I", body, pos)
        pos += 4
        size = header >> 20
        if size == 0xfff:
            if pos + 4 > len(body):
                raise ValueError("확장 본문 레코드를 읽을 수 없습니다.")
            size, = struct.unpack_from("<I", body, pos)
            pos += 4
        end = pos + size
        if end > len(body):
            raise ValueError("본문 레코드 끝을 확인할 수 없습니다.")
        yield header & 0x3ff, (header >> 10) & 0x3ff, start, pos, end
        pos = end


def _text_matches(body, phrase):
    for start, end in _text_ranges(body):
        yield from _aligned_matches(body, phrase, start, end)


def _text_ranges(body):
    """Yield plain UTF-16 runs outside fields and inline control payloads."""
    for tag, level, record, pos, end in _records(body):
        if tag == 67:  # HWPTAG_PARA_TEXT
            size = end - pos
            if size % 2:
                raise ValueError("문단 문자 경계가 올바르지 않습니다.")
            cursor = start = pos
            field_depth = 0
            while cursor < end:
                code, = struct.unpack_from("<H", body, cursor)
                if code >= 32:
                    cursor += 2
                    continue
                if field_depth == 0:
                    yield start, cursor
                if code == 3:
                    field_depth += 1
                elif code == 4:
                    field_depth -= 1
                    if field_depth < 0:
                        raise ValueError("여러 문단에 걸친 필드는 연결 앱에서 편집해 주세요.")
                cursor += 2 if code in (0, 10, 13) or code >= 24 else 16
                if cursor > end:
                    raise ValueError("문단 제어 문자 경계를 확인할 수 없습니다.")
                start = cursor
            if field_depth:
                raise ValueError("여러 문단에 걸친 필드는 연결 앱에서 편집해 주세요.")
            yield start, end


def _aligned_matches(data, phrase, start, end):
    pos = data.find(phrase, start, end)
    while pos >= 0:
        if (pos - start) % 2 == 0:
            yield pos
        pos = data.find(phrase, pos + 1, end)


def _resize_plain_paragraph(body, offset, old, new):
    """Resize a single-style, single-line HWP 5 paragraph (format tables 58–62)."""
    unsupported = "길이가 다른 문구는 제어 문자와 여러 서식이 없는 한 줄 문단에서 바꿀 수 있습니다."
    previous = None
    records = _records(body)
    for record in records:
        tag, level, start, data, end = record
        if tag == 67 and data <= offset < end:
            break
        previous = record
    else:
        raise ValueError(unsupported)
    if not previous or previous[0] != 66 or previous[1] + 1 != level:
        raise ValueError(unsupported)
    header_start, header_end = previous[3:]
    if header_end - header_start < 22:
        raise ValueError(unsupported)
    char_count = struct.unpack_from("<I", body, header_start)[0]
    style_count, range_count, line_count = struct.unpack_from("<HHH", body, header_start + 12)
    text = body[data:end].decode("utf-16-le")
    if ((char_count & 0x7fffffff) != (end - data) // 2 or not text.endswith("\r")
            or not text[:-1].isprintable() or (style_count, range_count, line_count) != (1, 0, 1)):
        raise ValueError(unsupported)
    children = []
    for child, child_level, _, child_data, child_end in records:
        if child_level < level:
            break
        if child_level != level or child not in (68, 69) or len(children) >= 2:
            raise ValueError(unsupported)
        children.append((child, body[child_data:child_end]))
    if ([tag for tag, _ in children] != [68, 69]
            or len(children[0][1]) != 8 or len(children[1][1]) != 36
            or any(payload[:4] != bytes(4) for _, payload in children)):
        raise ValueError(unsupported)
    payload = body[data:offset] + new + body[offset + len(old):end]
    if len(new) > len(old):
        # The saved layout has one line. Estimate conservatively from its text
        # height and available width; leave long replacements to the layout editor.
        segment = children[1][1]
        height = struct.unpack_from("<i", segment, 12)[0]
        width = struct.unpack_from("<i", segment, 28)[0]
        visible = payload[:-2].decode("utf-16-le")
        half_units = sum(1 if char == " " else 2 for char in visible)
        if height <= 0 or width <= 0 or (half_units + 2) * height > 2 * width:
            raise ValueError("현재 한 줄의 너비를 넘길 수 있습니다. 문구를 줄이거나 연결 앱에서 편집해 주세요.")
    count = (char_count & 0x80000000) | (len(payload) // 2)
    tag_level = 67 | (level << 10)
    if len(payload) >= 0xfff or data - start == 8:
        encoded = struct.pack("<II", tag_level | (0xfff << 20), len(payload))
    else:
        encoded = struct.pack("<I", tag_level | (len(payload) << 20))
    return (body[:header_start] + struct.pack("<I", count) + body[header_start + 4:start]
            + encoded + payload + body[end:])


def _legacy_parts(package):
    names = {tuple(path) for path in package.listdir()}
    if ("FileHeader",) not in names or package.get_size("FileHeader") > 4096:
        raise ValueError("한글 HWP 5 문서의 헤더를 읽을 수 없습니다.")
    header = package.openstream("FileHeader").read()
    if len(header) < 44 or not header.startswith(b"HWP Document File") or header[35] != 5:
        raise ValueError("한글 HWP 5 문서만 지원합니다.")
    if _protected(header):
        raise ValueError("보호된 문서입니다. 연결 앱에서 열어 주세요.")
    flags = int.from_bytes(header[36:40], "little")
    if flags & ~1 or any(
        name[0] in {"DocHistory", "ViewText", "XMLTemplate"}
        or (name[0] == "DocOptions" and name[-1] != "_LinkDoc") for name in names
    ):
        raise ValueError("이 문서의 부가 기능을 보존하려면 연결 앱에서 편집해 주세요.")
    if ("PrvText",) not in names or package.get_size("PrvText") > 1024 * 1024:
        raise ValueError("선택한 문구를 본문 미리 보기에서 확인할 수 없습니다.")
    preview = package.openstream("PrvText").read()
    preview_text = preview.decode("utf-16-le")
    sections = sorted(name for name in names if name[0] == "BodyText")
    if not sections or any(len(s) != 2 or not re.fullmatch(r"Section\d+", s[1]) for s in sections):
        raise ValueError("본문 구역의 형식을 확인할 수 없습니다.")
    return preview_text, sections, bool(flags & 1)


def _prepare_copy(package, old, new):
    preview_text, sections, flags = _legacy_parts(package)
    if preview_text.count(old) != 1:
        raise ValueError("미리 보기에서 한 번만 나오는 문구를 선택해 주세요.")
    original, replacement = old.encode("utf-16-le"), new.encode("utf-16-le")
    remaining = _BODY_LIMIT
    changes = {("PrvText",): preview_text.replace(old, new, 1).encode("utf-16-le")}
    matched = False
    for section in sections:
        raw = package.openstream(section).read()
        body, has_trailer = _section_content(raw, bool(flags & 1), remaining)
        remaining -= len(body)
        for offset in _text_matches(body, original):
            if matched:
                raise ValueError("본문에서 문구가 여러 번 발견되었습니다. 범위를 넓혀 주세요.")
            matched = True
            if len(original) == len(replacement):
                edited = body[:offset] + replacement + body[offset + len(original):]
            else:
                edited = _resize_plain_paragraph(body, offset, original, replacement)
            if flags & 1:
                compressor = zlib.compressobj(wbits=-15)
                data = compressor.compress(edited) + compressor.flush()
                if has_trailer:
                    data += struct.pack("<II", zlib.crc32(edited), len(edited))
            else:
                data = edited
            changes[section] = data
    if not matched:
        raise ValueError("실제 본문의 단일 텍스트 구간에서 원문을 확인할 수 없습니다.")
    return changes


def _rewrite_streams(path, changes, remove_thumbnail):
    # Open the private copy through Windows Structured Storage, never Hancom/OLE automation.
    import pythoncom
    from win32com import storagecon

    mode = storagecon.STGM_READWRITE | storagecon.STGM_SHARE_EXCLUSIVE
    root = pythoncom.StgOpenStorage(str(path), None, mode)
    for parts, content in changes.items():
        parent = root if len(parts) == 1 else root.OpenStorage(parts[0], None, mode)
        stream = parent.OpenStream(parts[-1], None, mode)
        stream.SetSize(len(content))
        if stream.Write(content) != len(content):
            raise OSError("본문 스트림을 모두 기록하지 못했습니다.")
        stream.Commit(0)
        del stream
        if parent is not root:
            parent.Commit(0)
        del parent
    if remove_thumbnail:
        root.DestroyElement("PrvImage")
    root.Commit(0)


def _commit_streams(stage, changes):
    import olefile
    with olefile.OleFileIO(str(stage)) as before:
        names = {tuple(p) for p in before.listdir()}
        expected = {p: hashlib.sha256(changes[p] if p in changes else before.openstream(p).read()).digest()
                    for p in names if p != ("PrvImage",)}
    _rewrite_streams(stage, changes, ("PrvImage",) in names)
    with olefile.OleFileIO(str(stage)) as after:
        saved = {tuple(p): hashlib.sha256(after.openstream(p).read()).digest() for p in after.listdir()}
        if saved != expected:
            raise OSError("서식과 본문의 보존 검사를 통과하지 못했습니다.")


def legacy_runs(package):
    preview, sections, compressed = _legacy_parts(package)
    runs, bodies = {}, {}
    remaining = _BODY_LIMIT
    for section in sorted(sections, key=lambda key: int(key[1][7:])):
        body, trailer = _section_content(package.openstream(section).read(), compressed, remaining)
        remaining -= len(body)
        bodies[section] = (body, trailer)
        for a, b in _text_ranges(body):
            if b > a:
                runs[section, a] = body[a:b].decode("utf-16-le")
    return runs, bodies, preview, compressed


def edit_legacy_stage(stage, edits):
    """Only called on a private file. Apply offsets from right to left per section."""
    import olefile
    import pythoncom
    pythoncom.CoInitialize()
    try:
        with olefile.OleFileIO(str(stage)) as package:
            runs, bodies, preview, compressed = legacy_runs(package)
        changed = {}
        # Floating tables may precede the title in PrvText. Match whole runs
        # longest-first, never guess when counts disagree or positions overlap.
        from collections import defaultdict
        groups = defaultdict(list)
        for key, text in runs.items():
            groups[text].append(key)
        patches = []
        taken = bytearray(len(preview))
        for text in sorted(groups, key=len, reverse=True):
            positions = []
            for match in re.finditer(re.escape(text), preview):
                a, b = match.span()
                if not any(taken[a:b]):
                    positions.append((a, b))
            if len(positions) != len(groups[text]):
                if any(k in edits for k in groups[text]):
                    raise ValueError("저장된 한글 미리 보기와 본문을 대조할 수 없습니다.")
                continue
            for key, (a, b) in zip(groups[text], positions):
                taken[a:b] = bytes([1]) * (b-a)
                if key in edits:
                    patches.append((a, b, edits[key]))
        if len(patches) != len(edits):
            raise ValueError("한글 본문 위치가 바뀌었습니다.")
        for start, end, value in sorted(patches, reverse=True):
            if not value or not value.isprintable() or any(ord(c) > 65535 for c in value):
                raise ValueError("한글 문단은 비우거나 제어 문자, 이모지를 넣을 수 없습니다.")
            preview = preview[:start] + value + preview[end:]
        changed[("PrvText",)] = preview.encode("utf-16-le")
        for section, (body, trailer) in bodies.items():
            keys = [k for k in edits if k[0] == section]
            if not keys:
                continue
            for key in sorted(keys, reverse=True):
                offset = key[1]
                old = runs[key].encode("utf-16-le")
                new = edits[key].encode("utf-16-le")
                if len(old) == len(new):
                    body = body[:offset] + new + body[offset+len(old):]
                else:
                    body = _resize_plain_paragraph(body, offset, old, new)
            data = body
            if compressed:
                data = zlib.compress(body, wbits=-15)
                if trailer:
                    data += struct.pack("<II", zlib.crc32(body), len(body))
            changed[section] = data
        _commit_streams(stage, changed)
        with olefile.OleFileIO(str(stage)) as check:
            values = legacy_runs(check)[0]
            if list(values.values()) != [edits.get(k, v) for k, v in runs.items()]:
                raise ValueError("저장한 한글 문구가 일치하지 않습니다.")
    finally:
        pythoncom.CoUninitialize()


def _source_digest(source):
    if source.stat().st_size > _FILE_LIMIT:
        raise ValueError("16 MB 이하의 HWP 파일을 선택해 주세요.")
    with source.open("rb") as stream:
        data = stream.read(_FILE_LIMIT + 1)
    if len(data) > _FILE_LIMIT:
        raise ValueError("16 MB 이하의 HWP 파일을 선택해 주세요.")
    return hashlib.sha256(data).digest()


def save_legacy_replacement_copy(source, destination, old, new):
    """Replace one literal in HWP 5 body text and publish an independently verified new copy."""
    import olefile

    if os.name != "nt":
        raise ValueError("HWP 사본 편집은 Windows에서 사용할 수 있습니다.")
    source, destination = Path(source), Path(destination)
    if source.suffix.lower() != ".hwp" or destination.suffix.lower() != ".hwp":
        raise ValueError("HWP 파일을 선택해 주세요.")
    if not old or not new or old == new or max(len(old), len(new)) > 512:
        raise ValueError("서로 다른 원문과 새 문구를 각각 1–512자로 입력해 주세요.")
    if any(not char.isprintable() or ord(char) > 0xffff for char in old + new):
        raise ValueError("줄바꿈과 특수 제어 문자 없이 한 줄 문구를 입력해 주세요.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("새 파일 이름을 선택해 주세요. 기존 파일은 보존됩니다.")
    snapshot = _source_digest(source)
    # CopyFile preserves Windows alternate streams, including zone information.
    from win32file import CopyFile
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        stage = Path(directory) / "copy.hwp"
        CopyFile(str(source), str(stage), True)
        if _source_digest(stage) != snapshot:
            raise OSError("복사하는 동안 원본이 바뀌었습니다.")
        if stage.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
            stage.chmod(stat.S_IREAD | stat.S_IWRITE)
        with olefile.OleFileIO(str(stage)) as before:
            changes = _prepare_copy(before, old, new)
        _commit_streams(stage, changes)
        if _source_digest(source) != snapshot:
            raise OSError("원본이 바뀌었습니다. 다시 열어 주세요.")
        # Windows rename fails atomically when another process has created destination.
        os.rename(stage, destination)
    return destination


def show_legacy_editor(parent, path, selected_text=""):
    from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                                 QLabel, QLineEdit, QMessageBox)

    path = Path(path)
    try:
        initial_digest = _source_digest(path)
    except (ValueError, OSError) as exc:
        QMessageBox.warning(parent, "HWP 문구 수정", str(exc))
        return None
    dialog = QDialog(parent)
    dialog.setWindowTitle("HWP 문구 수정 · 사본 저장")
    form = QFormLayout(dialog)
    instructions = QLabel("본문에 한 번 나오는 문구를 새 사본에서 바꿉니다. 한 가지 서식으로 된 "
                          "한 줄 문단은 길이를 늘리거나 줄일 수 있습니다. 복합 문단은 같은 길이로 교정하세요.")
    instructions.setWordWrap(True)
    form.addRow(instructions)
    original = QLineEdit(selected_text[:512], dialog)
    replacement = QLineEdit(dialog)
    for field in (original, replacement):
        field.setMaxLength(512)
    form.addRow("원문", original)
    form.addRow("새 문구", replacement)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    save = buttons.button(QDialogButtonBox.StandardButton.Save)
    save.setText("새 HWP 사본 저장…")
    form.addRow(buttons)
    result = None

    def save_copy():
        nonlocal result
        source = Path(path)
        target, _ = QFileDialog.getSaveFileName(dialog, "새 HWP 사본 저장", str(source.with_stem(source.stem + "_수정")), "한글 (*.hwp)")
        if not target:
            return
        try:
            if _source_digest(source) != initial_digest:
                raise OSError("편집 창을 연 뒤 원본이 바뀌었습니다. 다시 열어 주세요.")
            result = save_legacy_replacement_copy(source, target, original.text(), replacement.text())
        except Exception as exc:
            QMessageBox.warning(dialog, "사본을 저장할 수 없습니다", str(exc))
            return
        dialog.accept()

    buttons.accepted.connect(save_copy)
    buttons.rejected.connect(dialog.reject)
    (replacement if selected_text else original).setFocus()
    dialog.exec()
    return result
