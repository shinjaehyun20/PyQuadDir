"""Parse inspector data off the GUI thread and deliver it to the active selection."""
from pathlib import Path
from datetime import datetime
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage, QImageReader, QPixmap
from pyquaddir_render import RICH


def inspect(panel, path, api, limit=65536):
    jobs = panel.main_window.jobs
    jobs.cancel(panel, "preview")
    panel.more.hide()
    panel.img_label.clear()
    panel.img_label.show()
    panel.meta_label.clear()
    if not path:
        panel.img_label.setText("항목을 선택하세요.")
        return
    panel.img_label.setText("미리보기 읽는 중…")
    seq = panel._inspect_seq
    preview = panel.mode == "preview"
    diff = preview and panel.is_diff_mode_enabled()
    provider = panel.diff_provider
    dark = panel.main_window.dark_mode
    p = Path(path)

    def read(stop, emit):
        st = p.stat()
        ext = p.suffix.lower()
        if p.is_dir():
            return st, "folder", None
        if diff and callable(provider):
            html = provider(path, dark)
            if html:
                return st, "diff", html
        if ext in api["IMAGE_EXTENSIONS"]:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(QSize(300, 260), Qt.AspectRatioMode.KeepAspectRatio))
            return st, "image", (size, reader.read())
        if not preview:
            return st, "details", api["diagnose_file_health"](path)
        if ext == ".hwp":
            from pyquaddir_hwp_preview import legacy_preview, cover_image
            text = legacy_preview(path)
            if text.startswith("문서에 저장된 미리 보기"):
                return st, "hwp", (QImage.fromData(cover_image(path)), text)
            return st, "text", text
        if ext in RICH:
            from pyquaddir_viewer import prepare
            return st, "rich", prepare(p, stop)
        if ext in api["TEXT_PREVIEW_EXTENSIONS"]:
            with p.open("rb") as f:
                head = f.read(512)
            if (head.startswith((b"PK\x03\x04", b"%PDF-", b"\xd0\xcf\x11\xe0")) or
                    (b"\0" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")))):
                return st, "text", "바이너리 파일입니다. 연결 앱에서 확인하세요."
            content, _ = api["read_text_file_smart"](path, max_bytes=limit)
            return st, "plain", content
        return st, "text", "기본 앱에서 열어 내용을 확인하세요."

    def show(result):
        if seq != panel._inspect_seq or getattr(panel.doc_editor, "document", None) is not None:
            return
        st, kind, value = result
        panel.img_label.hide()
        panel.meta_label.show()
        size = api["format_size"](st.st_size)
        if not preview:
            stamp = lambda t: datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")
            lines = [f"이름 · {p.name}", "유형 · " + ("폴더" if kind == "folder" else p.suffix),
                     f"위치 · {p.parent}", f"크기 · {size} ({st.st_size:,} 바이트)"]
            if kind == "image":
                lines.append(f"해상도 · {value[0].width()} × {value[0].height()} px")
            if kind == "details":
                lines.append(f"헤더 진단 · {value.get('title', '')} {value.get('header_hex', '')}")
            lines += [f"수정한 날짜 · {stamp(st.st_mtime)}", f"만든 날짜 · {stamp(st.st_ctime)}",
                      f"액세스한 날짜 · {stamp(st.st_atime)}"]
            panel.meta_label.setPlainText("\n".join(lines))
            return
        panel.meta_label.setPlainText(f"{p.name} ({size})")
        if kind == "folder":
            panel._start_directory_xray_preview(path, seq, dark)
            panel.meta_label.setPlainText(p.name + " · 폴더 분석")
        elif kind == "image":
            panel.img_label.show()
            if value[1].isNull():
                panel.img_label.setText("이미지를 읽을 수 없습니다.")
            else:
                panel.img_label.setPixmap(QPixmap.fromImage(value[1]))
        elif kind == "hwp":
            image, text = value
            if getattr(panel, "standalone", False) and hasattr(panel, "split_view"):
                from PyQt6.QtWidgets import QSplitter, QLabel, QPlainTextEdit
                hwp_split = QSplitter(Qt.Orientation.Horizontal)
                hwp_split.setChildrenCollapsible(False)
                cover = QLabel()
                cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
                dark_bg = "#121418" if panel.main_window.dark_mode else "#E2E8F0"
                cover.setStyleSheet(f"background:{dark_bg};padding:12px;border-radius:6px;")
                if not image.isNull():
                    cover.setPixmap(QPixmap.fromImage(image).scaled(
                        520, 680, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                else:
                    cover.setText("표지 미리보기 없음")
                body = QPlainTextEdit(text)
                body.setReadOnly(True)
                hwp_split.addWidget(cover)
                hwp_split.addWidget(body)
                hwp_split.setSizes([500, 560])
                panel._hwp_split = hwp_split
                panel.split_view.insertWidget(0, hwp_split)
                panel.split_view.show()
                panel.text_preview.setPlainText(text)
            else:
                if not image.isNull():
                    panel.img_label.setPixmap(QPixmap.fromImage(image).scaled(
                        300, 245, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    panel.img_label.show()
                panel.text_preview.setPlainText(text)
                panel.text_preview.show()
        elif kind == "rich":
            from pyquaddir_viewer import DocumentView
            panel.meta_label.hide()
            view = panel.rich = DocumentView(panel, p, value)
            panel.split_view.insertWidget(0, view)
            panel.split_view.setSizes([3, 2])
            panel.split_view.show()
            view.show()
        elif kind in ("html", "diff"):
            panel._set_html_browser_content(value)
            panel.html_browser.show()
        else:
            panel.text_preview.setPlainText(value)
            panel.text_preview.show()
        panel.more.setVisible(kind in ("plain", "html") and st.st_size > limit)
        panel.preview_limit = limit

    def failed(reason):
        if seq == panel._inspect_seq:
            panel.img_label.show()
            panel.img_label.setText("미리보기 실패 · " + reason)
    jobs.start(panel, "preview", read, None, show, error=failed)
