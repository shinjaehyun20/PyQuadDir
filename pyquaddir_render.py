"""Local, isolated document conversion. Only snapshots enter the converters."""
from base64 import b64encode
from contextlib import contextmanager
from concurrent.futures import CancelledError
import shutil
from html import escape
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import os
from pathlib import Path
import posixpath
import re
import subprocess
import tempfile
import time
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile

WEB = {".html", ".htm", ".xhtml", ".css"}
OFFICE = {".pptx", ".docx"}
RICH = WEB | OFFICE | {".md", ".json", ".pdf", ".xlsx", ".xlsm", ".hwpx"}


def xml(data):
    if b"<!DOCTYPE" in data.upper() or b"\0" in data[:16]:
        raise ValueError("지원하지 않는 XML 형식입니다.")
    return ET.fromstring(data)


def package(raw):
    book = ZipFile(BytesIO(raw))
    infos = book.infolist()
    if (len(infos) > 15000 or len(set(book.namelist())) != len(infos)
            or sum(i.file_size for i in infos) > 256 * 1024**2 or any(i.flag_bits & 1 for i in infos)):
        book.close()
        raise ValueError("암호화된 문서이거나 미리 보기 한도를 넘었습니다.")
    return book


def ordered_parts(book, main, tag, fallback):
    """Match workbook/presentation relationships, including absolute OPC paths."""
    folder, name = posixpath.split(main)
    rel_path = f"{folder}/_rels/{name}.rels"
    ordered = list(xml(book.read(main)).iterfind(f".//{{*}}{tag}"))
    if rel_path in book.namelist():
        rels = {r.get("Id"): posixpath.normpath(posixpath.join(folder, unquote(r.get("Target", "")))).lstrip("/")
                for r in xml(book.read(rel_path)) if r.get("TargetMode") != "External"}
        for node in ordered:
            rid = next((v for k, v in node.attrib.items() if k.endswith("}id")), None)
            part = rels.get(rid)
            if part and re.fullmatch(fallback, part):
                yield node, part
    else:
        paths = sorted((s for s in book.namelist() if re.fullmatch(fallback, s)),
                       key=lambda s: int(re.search(r"(\d+)\.xml$", s)[1]))
        yield from zip(ordered, paths)


def slides(book):
    return [part for _, part in ordered_parts(book, "ppt/presentation.xml", "sldId",
                                               r"ppt/slides/slide\d+\.xml")]


def slide_outline(raw, limit=12000):
    with package(raw) as book:
        pages = []
        for path in slides(book):
            page = xml(book.read(path))
            rows = ["".join(t.text or "" for t in p.iterfind(".//{*}t"))
                    for p in page.iterfind(".//{*}p")]
            pages.append("\n".join(s for s in rows if s.strip())[:limit])
        if not pages:
            raise ValueError("슬라이드 목록을 읽을 수 없습니다.")
        return pages


def _program(relative):
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.getenv(key):
            p = Path(os.environ[key]) / relative
            if p.is_file():
                return str(p)
    return None


@contextmanager
def _conversion_folder(prefix):
    folder = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield folder
    finally:
        # A browser launcher can exit before its profile database closes.
        for delay in (0.15, 0.3, 0.6, 1):
            try:
                shutil.rmtree(folder)
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(delay)
        else:
            shutil.rmtree(folder, ignore_errors=True)


def _run(args, out, stop, timeout, browser=False):
    if stop.is_set():
        raise CancelledError
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("QT_", "PYTHONHOME", "PYTHONPATH", "QDIR_")):
            env.pop(key)
    with subprocess.Popen(args, cwd=out.parent, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        until = time.monotonic() + timeout
        while proc.poll() is None:
            if stop.wait(.1) or time.monotonic() >= until:
                if os.name == "nt":
                    subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"),
                                    "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                else:
                    proc.kill()
                raise ValueError("변환을 취소했거나 시간이 초과됐습니다.")
    # Edge can hand off printing to its private profile process and exit early.
    while time.monotonic() < until and not stop.is_set():
        if out.is_file() and out.stat().st_size:
            try:
                with out.open("rb") as stream:
                    stream.seek(max(0, out.stat().st_size - 64))
                    if b"%%EOF" in stream.read():
                        break
            except OSError:
                pass
        if not browser:
            break
        stop.wait(.1)
    if stop.is_set():
        raise CancelledError
    if not out.is_file() or not 0 < out.stat().st_size <= 128 * 1024**2:
        raise ValueError("페이지를 만들지 못했습니다. 연결 앱에서 확인하세요.")
    result = out.read_bytes()
    if not result.startswith(b"%PDF-"):
        raise ValueError("문서 변환 결과를 읽을 수 없습니다.")
    return result


_last_pages = (None, None)


def office_pdf(raw, ext, stop):
    global _last_pages
    key = ext, sha256(raw).digest()
    cached, pdf = _last_pages
    if cached == key:
        return pdf
    program = _program("LibreOffice/program/soffice.com")
    if not program:
        raise ValueError("페이지 보기에는 LibreOffice가 필요합니다.")
    with package(raw) as book:
        for name in book.namelist():
            if name.lower().endswith(("vbaproject.bin", ".exe")) or "/activex/" in name.lower():
                raise ValueError("활성 콘텐츠가 있어 간략 보기로 엽니다.")
            if name.endswith(".rels"):
                for rel in xml(book.read(name)):
                    if rel.get("TargetMode") == "External" and not rel.get("Type", "").endswith("/hyperlink"):
                        raise ValueError("외부 연결이 있어 간략 보기로 엽니다.")
    with _conversion_folder("pq-pages-") as base:
        src = base / ("document" + ext)
        src.write_bytes(raw)
        profile = base / "profile"
        user = profile / "user"
        user.mkdir(parents=True)
        (user / "registrymodifications.xcu").write_text(
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '</item></oor:items>', encoding="utf-8")
        export = "impress" if ext == ".pptx" else "writer"
        result = _run([program, "-env:UserInstallation=" + profile.as_uri(), "--headless", "--norestore",
                     "--convert-to", "pdf:" + export + '_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}',
                     "--outdir", str(base), str(src)], src.with_suffix(".pdf"), stop, 120)
        if len(result) <= 32 * 1024**2:
            _last_pages = key, result
        return result


class LocalPage(HTMLParser):
    """Rebuild a static document with only local images and styles, under a CSP."""
    skip = {"script", "iframe", "object", "embed", "base", "meta", "link", "frame", "applet",
            "audio", "video", "source", "track", "portal", "noscript", "template"}
    allowed = {"class", "id", "style", "alt", "width", "height", "type", "value", "checked",
               "selected", "disabled", "colspan", "rowspan", "placeholder", "dir", "lang",
               "role", "open", "viewbox", "d", "fill", "stroke", "x", "y", "rx", "ry", "r",
               "cx", "cy", "x1", "x2", "y1", "y2", "points", "transform", "stroke-width"}

    def __init__(self, source, css_file=None, draft=None):
        super().__init__()
        self.folder = source.resolve().parent
        self.css_file = css_file.resolve() if css_file else None
        self.draft = draft
        self.linked = False
        self.style = False
        self.script = False
        self.output = []
        self.remaining = 12 * 1024**2
        self.assets = 0

    def asset(self, url, folder):
        try:
            if not url or len(url) > 2048 or ":" in url or "\\" in url or url.startswith("/"):
                return None
            name = unquote(urlsplit(url).path)
            if not name or ":" in name or "\\" in name or name.startswith("/"):
                return None
            path = (folder / name).resolve()
            if not path.is_relative_to(self.folder) or self.assets >= 128:
                return None
            if path.is_file() and path.stat().st_size <= self.remaining:
                self.remaining -= path.stat().st_size
                self.assets += 1
                return path
        except (OSError, ValueError, RuntimeError):
            return None

    def image(self, url, folder):
        path = self.asset(url, folder)
        if path and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
            mime = path.suffix[1:].lower().replace("jpg", "jpeg")
            return f"data:image/{mime};base64," + b64encode(path.read_bytes()).decode("ascii")
        return ""

    def css(self, text, folder):
        text = re.sub(r"@import\b[^;]+;?", "", text, flags=re.I)
        return re.sub(r"""url\(\s*['"]?([^'")]+)['"]?\s*\)""",
                      lambda m: 'url("' + self.image(m[1].strip(), folder) + '")',
                      text.replace("<", r"\3c "), flags=re.I)

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        self.script = tag == "script"
        if tag == "link" and "stylesheet" in (data.get("rel") or "").lower().split():
            p = self.asset(data.get("href"), self.folder)
            if p and p.suffix.lower() == ".css":
                if p == self.css_file:
                    self.linked = True
                    value = self.draft
                else:
                    from pyquaddir_document_edit import _decode_text
                    value = _decode_text(p.read_bytes())[0]
                self.output.append("<style>" + self.css(value, p.parent) + "</style>")
        if tag in self.skip or not re.fullmatch("[a-z][a-z0-9-]*", tag):
            return
        self.style = tag == "style"
        safe = []
        for key, val in attrs:
            if key == "src" and tag == "img":
                val = self.image(val, self.folder)
            elif key == "style":
                val = self.css(val or "", self.folder)
            elif key not in self.allowed and not re.fullmatch(r"(?:data|aria)-[\w-]+", key):
                continue
            safe.append(f' {key}="{escape(val or "", quote=True)}"')
        self.output.append("<" + tag + "".join(safe) + ">")

    def handle_endtag(self, tag):
        self.script = False
        if tag not in self.skip and re.fullmatch("[a-z][a-z0-9-]*", tag):
            self.output.append(f"</{tag}>")
        self.style = False

    def handle_data(self, data):
        if self.script:
            return
        self.output.append(self.css(data, self.folder) if self.style else escape(data))


def web_page(path, text, companion=None, width=1120):
    css = path.suffix.lower() == ".css"
    target = companion or path
    page = LocalPage(target, path if css else None, text)
    if css:
        if companion:
            from pyquaddir_document_edit import _decode_text
            if companion.stat().st_size > 4 * 1024**2:
                raise ValueError("HTML이 4 MB를 넘습니다.")
            text = _decode_text(companion.read_bytes())[0]
        else:
            text = ('<main class="container"><section class="card"><h1>제목 예시</h1>'
                    '<p>본문과 <strong>강조 문구</strong></p><button class="btn">버튼</button>'
                    '<ul><li>목록 항목</li></ul></section></main>')
    page.feed(text)
    page.close()
    body = "".join(page.output)
    if css and not page.linked:
        body += "<style>" + page.css(page.draft, path.parent) + "</style>"
    return ('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:; '
            'base-uri \'none\'; form-action \'none\'">' + body +
            f"<style>@page{{size:{width}px {max(960, int(width * 1.35))}px;margin:0}}"
            "*{-webkit-print-color-adjust:exact!important}</style>")


def web_pdf(page, stop):
    program = _program("Microsoft/Edge/Application/msedge.exe") or _program("Google/Chrome/Application/chrome.exe")
    if not program:
        raise ValueError("웹 페이지 보기에는 Edge 또는 Chrome이 필요합니다.")
    with _conversion_folder("pq-web-") as base:
        src, out = base / "page.html", base / "page.pdf"
        src.write_text(page, encoding="utf-8")
        return _run([program, "--headless=new", "--no-first-run", "--disable-gpu", "--disable-extensions",
                     "--disable-background-networking", "--disable-sync", "--no-default-browser-check",
                     "--user-data-dir=" + str(base / "profile"), "--no-pdf-header-footer",
                     "--print-to-pdf=" + str(out), src.as_uri()], out, stop, 30, browser=True)


def hwpx_html(raw):
    """Show structured HWPX paragraphs and tables without loading linked resources."""
    def render(node):
        tag = node.tag.split("}")[-1]
        if tag == "t":
            return escape(node.text or "")
        if tag == "lineBreak":
            return "<br>"
        content = "".join(render(child) for child in node)
        if tag == "tbl":
            return ('<table border="1" cellspacing="0" cellpadding="6" width="100%" '
                    'style="border-color:#94a3b8">' + content + "</table>")
        if tag == "tr":
            return "<tr>" + content + "</tr>"
        if tag == "tc":
            span = node.find("{*}cellSpan")
            cols, rows = ((min(100, max(1, int(span.get(k, 1)))) for k in ("colSpan", "rowSpan"))
                          if span is not None else (1, 1))
            return f'<td colspan="{cols}" rowspan="{rows}">{content}</td>'
        if tag == "p" and "<table" not in content:
            return "<p>" + content + "</p>"
        return content
    with package(raw) as book:
        parts = sorted((n for n in book.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
                       key=lambda n: int(re.search(r"(\d+)\.xml$", n)[1]))
        if not parts:
            raise ValueError("본문을 찾을 수 없습니다.")
        return "<hr>".join(render(xml(book.read(part))) for part in parts)
