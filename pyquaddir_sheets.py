"""Read workbook coordinates by relationship and save simple cell edits to a new copy."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
import copy
import re
from xml.parsers import expat
from xml.sax.saxutils import escape
from zipfile import ZipFile

from pyquaddir_render import ordered_parts, package, xml


def letters(column):
    text = ""
    while column:
        column, digit = divmod(column - 1, 26)
        text = chr(65 + digit) + text
    return text


def position(address):
    m = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", address)
    if not m:
        raise ValueError("셀 주소를 확인하세요.")
    column = 0
    for c in m[1]:
        column = 26 * column + ord(c) - 64
    return int(m[2]), column


def _text(node):
    return "".join(t.text or "" for t in node.iterfind(".//{*}t"))


def _color(node):
    return "#" + node.get("rgb")[-6:] if node is not None and node.get("rgb") else None


def _styles(book):
    if "xl/styles.xml" not in book.namelist():
        return []
    root = xml(book.read("xl/styles.xml"))
    def group(name):
        elem = root.find("{*}" + name)
        return list(elem) if elem is not None else []
    def fetch(group, index):
        i = int(index)
        return group[i] if 0 <= i < len(group) else None
    formats = {n.get("numFmtId"): n.get("formatCode", "") for n in group("numFmts")}
    fonts, fills, borders = group("fonts"), group("fills"), group("borders")
    styles = []
    for xf in group("cellXfs"):
        fid = xf.get("numFmtId", "0")
        st = {"format": formats.get(fid, fid)}
        font = fetch(fonts, xf.get("fontId", 0))
        fill = fetch(fills, xf.get("fillId", 0))
        border = fetch(borders, xf.get("borderId", 0))
        if font is not None:
            st.update(bold=font.find("{*}b") is not None, ink=_color(font.find("{*}color")))
            for prop in ("name", "sz"):
                element = font.find("{*}" + prop)
                if element is not None:
                    st[prop] = element.get("val")
        if fill is not None:
            st["fill"] = _color(fill.find(".//{*}fgColor"))
        if border is not None:
            st["edges"] = [n.tag.split("}")[-1] for n in border if n.get("style")]
        align = xf.find("{*}alignment")
        if align is not None:
            st["align"] = align.get("horizontal")
        styles.append(st)
    return styles


def _format(raw, fmt, mac):
    try:
        n = float(raw)
        if fmt in ("14", "15", "16", "17", "22") or re.search("yy|dd", fmt.lower()):
            base = datetime(1904, 1, 1) if mac else datetime(1899, 12, 30)
            return (base + timedelta(days=n)).strftime("%Y-%m-%d")
        if fmt in ("9", "10") or "%" in fmt:
            return format(n, ".2%" if fmt == "10" or ".00" in fmt else ".0%")
        if fmt in ("3", "4") or "#,##" in fmt:
            return format(n, ",.2f" if fmt == "4" or ".00" in fmt else ",.0f")
    except (ValueError, OverflowError):
        pass
    return raw


@dataclass
class Sheet:
    title: str
    part: str
    cells: dict = field(default_factory=dict)
    widths: dict = field(default_factory=dict)
    heights: dict = field(default_factory=dict)
    merges: list = field(default_factory=list)
    rows: int = 0
    cols: int = 0
    clipped: bool = False


def workbook(raw, max_rows=5000, max_cols=256):
    result = []
    count = 0
    with package(raw) as book:
        names = book.namelist()
        shared = list(xml(book.read("xl/sharedStrings.xml"))) if "xl/sharedStrings.xml" in names else []
        strings = [_text(si) for si in shared]
        styled = {i for i, si in enumerate(shared) if si.find(".//{*}r") is not None}
        styles = _styles(book)
        wb = xml(book.read("xl/workbook.xml"))
        mac = any(n.get("date1904") in ("1", "true") for n in wb.iterfind(".//{*}workbookPr"))
        locked = (wb.find("{*}workbookProtection") is not None or
                  any(s.lower().startswith("_xmlsignatures/") for s in names))
        for node, part in ordered_parts(book, "xl/workbook.xml", "sheet", r"xl/worksheets/[^/]+\.xml"):
            if node.get("state", "visible") != "visible":
                continue
            sheet = Sheet(node.get("name", "Sheet"), part)
            result.append(sheet)
            root = xml(book.read(part))
            protected = locked or root.find("{*}sheetProtection") is not None
            for col in root.iterfind(".//{*}col"):
                for c in range(int(col.get("min", 1)), min(max_cols, int(col.get("max", 1))) + 1):
                    sheet.widths[c] = 0 if col.get("hidden") == "1" else float(col.get("width", 10))
            r = 0
            for row in root.iterfind(".//{*}sheetData/{*}row"):
                r = int(row.get("r", r + 1))
                if not 1 <= r <= max_rows:
                    sheet.clipped = True
                    continue
                if row.get("hidden") == "1" or "ht" in row.attrib:
                    sheet.heights[r] = 0 if row.get("hidden") == "1" else float(row.get("ht"))
                c = 0
                for cell in row.iterfind("{*}c"):
                    address = cell.get("r")
                    rr, c = position(address) if address else (r, c + 1)
                    if c > max_cols or rr > max_rows:
                        sheet.clipped = True
                        continue
                    count += 1
                    if count > 250000:
                        raise ValueError("셀이 25만 개를 넘어 연결 앱에서 열어 주세요.")
                    kind = cell.get("t", "n")
                    idx = int(cell.get("s", 0))
                    style = styles[idx] if 0 <= idx < len(styles) else {}
                    value = cell.findtext("{*}v", "")
                    formula = cell.find("{*}f")
                    rich_string = kind == "s" and int(value) in styled
                    if kind == "inlineStr":
                        value = _text(cell)
                    elif kind == "s":
                        value = strings[int(value)]
                    elif kind == "b":
                        value = "TRUE" if value == "1" else "FALSE"
                    display = _format(value, style.get("format", ""), mac) if kind == "n" else value
                    if formula is not None and not display:
                        display = "=" + (formula.text or "")
                    writable = (not rich_string and not protected and address and formula is None and kind in ("n", "s", "inlineStr")
                                and not cell.attrib.keys() - {"r", "s", "t"}
                                and cell.find(".//{*}r") is None and cell.find("{*}extLst") is None)
                    sheet.cells[rr, c] = (display, style, address if writable else None, value)
                    sheet.rows, sheet.cols = max(rr, sheet.rows), max(c, sheet.cols)
            for merge in root.iterfind(".//{*}mergeCell"):
                a, b = map(position, merge.get("ref").split(":"))
                if b[0] <= max_rows and b[1] <= max_cols:
                    sheet.merges.append((*a, b[0]-a[0]+1, b[1]-a[1]+1))
                    sheet.rows, sheet.cols = max(b[0], sheet.rows), max(b[1], sheet.cols)
    if not result:
        raise ValueError("표시할 시트가 없습니다.")
    return result


def _replace_cells(data, changes):
    parser = expat.ParserCreate()
    offsets = []
    def start(tag, attrs):
        address = attrs.get("r")
        if tag.split(":")[-1] == "c" and address in changes:
            offsets.append([parser.CurrentByteIndex, tag, attrs.get("t", "n"), address])
    def end(tag):
        if offsets and len(offsets[-1]) == 4 and tag == offsets[-1][1]:
            offsets[-1].append(parser.CurrentByteIndex)
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(data, True)
    if (len(offsets) != len(changes) or {row[3] for row in offsets} != set(changes)
            or b"\0" in data[:32]):
        raise ValueError("셀 위치를 확인할 수 없습니다.")
    chunks, cursor = [], 0
    for left, tag, kind, address, right in offsets:
        if left < cursor:
            raise ValueError("셀 위치가 겹칩니다.")
        chunks.append(data[cursor:left])
        value, cursor = _cell_xml(data, left, tag, kind, right, changes[address])
        chunks.append(value)
    return b"".join(chunks) + data[cursor:]


def _cell_xml(data, left, tag, kind, right, text):
    if not text or len(text) > 32767 or re.search(r"[\x00-\x08\x0b-\x1f]", text):
        raise ValueError("빈 값이나 제어 문자가 있는 셀은 연결 앱에서 편집하세요.")
    opening = data[left:data.index(b">", left)+1]
    if not opening.endswith(b"/>"):
        right = data.index(b">", right)+1
    prefix = tag[:-1]
    number = kind == "n" and re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?", text)
    body = (f"<{prefix}v>{text}</{prefix}v>" if number else
            f'<{prefix}is><{prefix}t xml:space="preserve">{escape(text)}</{prefix}t></{prefix}is>')
    opening = re.sub(rb"""\s+t\s*=\s*("[^"]*"|'[^']*')""", b"", opening.rstrip(b"/>"))
    value = opening + (b' t="n">' if number else b' t="inlineStr">') + (body + f"</{tag}>").encode()
    return value, right


def cell_copy(path, raw, part, address, value, out):
    path, out = Path(path), Path(out)
    if path.suffix.lower() != ".xlsx" or out.suffix.lower() != ".xlsx":
        raise ValueError("XLSX 사본만 지원합니다.")
    if path.read_bytes() != raw:
        raise ValueError("파일이 변경되었습니다. 다시 열어 주세요.")
    result = updated_workbook(raw, {(part, address): value})
    with out.open("xb") as stream:
        stream.write(result)


def updated_workbook(raw, changes):
    sheets = {s.part: s for s in workbook(raw)}
    groups = {}
    for (part, address), value in changes.items():
        if not address or sheets[part].cells[position(address)][2] != address:
            raise ValueError("일반 값 셀만 수정할 수 있습니다.")
        groups.setdefault(part, {})[address] = value
    buf = BytesIO()
    with package(raw) as src, ZipFile(buf, "w") as dst:
        dst.comment = src.comment
        for info in src.infolist():
            data = src.read(info)
            if info.filename in groups:
                data = _replace_cells(data, groups[info.filename])
            dst.writestr(copy.copy(info), data)
    updated = {s.part: s for s in workbook(buf.getvalue())}
    for (part, address), value in changes.items():
        if updated[part].cells[position(address)][3] != value:
            raise ValueError("사본의 셀 값을 확인하지 못했습니다.")
    return buf.getvalue()
