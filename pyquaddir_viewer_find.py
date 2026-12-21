"""Non-modal inline Find, Results Jump List, and Selective Replace panel for document viewers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from PyQt6.QtCore import Qt, QSignalBlocker, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True)
class FindMatch:
    location: str
    snippet: str
    kind: str  # "segment" | "plain" | "pdf"
    seg_index: int = -1
    slide: int = 0
    start: int = 0
    end: int = 0


def _snippet(text: str, start: int, end: int, radius: int = 28) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    frag = text[lo:hi].replace("\n", " ").replace("\r", " ").replace("\t", " ")
    prefix = "…" if lo > 0 else ""
    suffix = "…" if hi < len(text) else ""
    return f"{prefix}{frag}{suffix}"


class ViewerFindPanel(QWidget):
    """Inline non-modal find/jump/selective-replace bar inside InspectorPane."""

    closed = pyqtSignal()

    def __init__(self, host_pane):
        super().__init__(host_pane)
        self.host = host_pane
        self.matches: List[FindMatch] = []
        self._current_row = -1
        self._replace_visible = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 5, 6, 5)
        outer.setSpacing(4)

        row1 = QHBoxLayout()
        row1.setSpacing(4)
        self.query_edit = QLineEdit()
        self.query_edit.setPlaceholderText("문서 내 찾기… (Enter: 다음)")
        self.query_edit.setClearButtonEnabled(True)
        self.query_edit.setAccessibleName("문서 내 찾기")
        row1.addWidget(self.query_edit, 1)

        self.case_cb = QCheckBox("대소문자")
        row1.addWidget(self.case_cb)

        self.count_label = QLabel("0건")
        self.count_label.setMinimumWidth(44)
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row1.addWidget(self.count_label)

        self.btn_prev = QPushButton("▲ 이전")
        self.btn_next = QPushButton("▼ 다음")
        self.btn_toggle_replace = QPushButton("바꾸기 ▾")
        self.btn_toggle_replace.setCheckable(True)
        self.btn_multi = QPushButton("여러 파일…")
        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedWidth(28)
        for btn in (self.btn_prev, self.btn_next, self.btn_toggle_replace, self.btn_multi, self.btn_close):
            btn.setAutoDefault(False)
            row1.addWidget(btn)
        outer.addLayout(row1)

        self.replace_row = QWidget()
        r_layout = QHBoxLayout(self.replace_row)
        r_layout.setContentsMargins(0, 0, 0, 0)
        r_layout.setSpacing(4)
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("바꿀 내용 (비우면 삭제)")
        self.replace_edit.setClearButtonEnabled(True)
        r_layout.addWidget(self.replace_edit, 1)
        self.btn_sel_all = QPushButton("모두 선택")
        self.btn_sel_none = QPushButton("모두 해제")
        self.btn_apply = QPushButton("선택 바꾸기 (0건)")
        self.btn_apply.setObjectName("ViewerApplyReplaceBtn")
        for btn in (self.btn_sel_all, self.btn_sel_none, self.btn_apply):
            btn.setAutoDefault(False)
            r_layout.addWidget(btn)
        self.replace_row.hide()
        outer.addWidget(self.replace_row)

        self.results = QTreeWidget()
        self.results.setHeaderLabels(["위치", "일치 문맥"])
        self.results.setMaximumHeight(168)
        self.results.setRootIsDecorated(False)
        self.results.setAlternatingRowColors(True)
        self.results.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.results.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.results.hide()
        outer.addWidget(self.results)

        self.query_edit.textChanged.connect(self.search)
        self.query_edit.returnPressed.connect(lambda: self.step(1))
        self.case_cb.toggled.connect(self.search)
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.btn_toggle_replace.toggled.connect(self._set_replace_visible)
        self.btn_multi.clicked.connect(self._open_multi_replace)
        self.btn_close.clicked.connect(self.close_panel)
        self.btn_sel_all.clicked.connect(lambda: self._set_all_checked(True))
        self.btn_sel_none.clicked.connect(lambda: self._set_all_checked(False))
        self.btn_apply.clicked.connect(self.apply_checked_replacements)
        self.results.itemClicked.connect(self._on_item_clicked)
        self.results.itemChanged.connect(lambda *_: self._refresh_checked_count())

        self.setObjectName("ViewerFindPanel")
        self.apply_theme(bool(getattr(getattr(host_pane, "main_window", None), "dark_mode", False)))
        self.hide()

    def apply_theme(self, dark: bool) -> None:
        bg, fg, bd, alt = (
            ("#172133", "#F8FAFC", "#334155", "#1E293B") if dark
            else ("#F1F5F9", "#0F172A", "#CBD5E1", "#FFFFFF")
        )
        self.setStyleSheet(f"""
            QWidget#ViewerFindPanel {{ background: {bg}; border: 1px solid {bd}; border-radius: 6px; }}
            QPushButton {{ padding: 3px 8px; border: 1px solid {bd}; border-radius: 4px; color: {fg}; background: {alt}; }}
            QPushButton:hover {{ background: #2563EB; color: white; border-color: #2563EB; }}
            QPushButton#ViewerApplyReplaceBtn:enabled {{ background: #2563EB; color: white; border-color: #2563EB; }}
            QTreeWidget {{ background: {alt}; color: {fg}; border: 1px solid {bd}; border-radius: 4px; }}
            QLabel {{ color: {fg}; background: transparent; }}
        """)

    def open_panel(self, replace: bool = False, initial: str = "") -> None:
        self.apply_theme(bool(getattr(getattr(self.host, "main_window", None), "dark_mode", False)))
        self.show()
        self.btn_toggle_replace.setChecked(replace)
        self._set_replace_visible(replace)
        if initial and "\n" not in initial and "\u2029" not in initial:
            self.query_edit.setText(initial)
        self.query_edit.setFocus()
        self.query_edit.selectAll()
        self.search()

    def close_panel(self) -> None:
        self.hide()
        self.closed.emit()

    def _set_replace_visible(self, visible: bool) -> None:
        self._replace_visible = bool(visible)
        self.replace_row.setVisible(self._replace_visible)
        self.btn_toggle_replace.setText("바꾸기 ▴" if self._replace_visible else "바꾸기 ▾")
        self._refresh_checked_count()

    def _open_multi_replace(self) -> None:
        if hasattr(self.host, "open_replace_dialog"):
            self.host.open_replace_dialog(replace=self._replace_visible, initial=self.query_edit.text())

    def _pattern(self) -> Optional[re.Pattern]:
        needle = self.query_edit.text()
        if not needle:
            return None
        flags = 0 if self.case_cb.isChecked() else re.IGNORECASE
        return re.compile(re.escape(needle), flags)

    def _collect_matches(self, pattern: re.Pattern) -> List[FindMatch]:
        found: List[FindMatch] = []
        edit = getattr(self.host, "doc_editor", None)
        if edit is not None and edit.document is not None:
            for seg_idx, node in enumerate(edit.document.segments):
                text = edit._changes.get(seg_idx, node.text)
                is_office = edit.document.kind in (".pptx", ".docx", ".hwpx")
                for m in pattern.finditer(text):
                    if is_office:
                        loc = node.label
                    else:
                        line_no = text.count("\n", 0, m.start()) + 1
                        loc = f"줄 {line_no}"
                    found.append(FindMatch(
                        location=loc,
                        snippet=_snippet(text, m.start(), m.end()),
                        kind="segment",
                        seg_index=seg_idx,
                        slide=getattr(node, "slide", 0),
                        start=m.start(),
                        end=m.end(),
                    ))
                    if len(found) >= 500:
                        return found
            return found

        rich = getattr(self.host, "rich", None)
        if rich is not None and getattr(rich, "pages", None):
            for page_idx, page_text in enumerate(rich.pages, 1):
                for m in pattern.finditer(page_text):
                    found.append(FindMatch(
                        location=f"{page_idx}쪽",
                        snippet=_snippet(page_text, m.start(), m.end()),
                        kind="pdf",
                        slide=page_idx,
                        start=m.start(),
                        end=m.end(),
                    ))
                    if len(found) >= 500:
                        return found
            return found

        if rich is not None and getattr(rich, "data", None) and isinstance(rich.data, str):
            text = rich.data
            for m in pattern.finditer(text):
                line_no = text.count("\n", 0, m.start()) + 1
                found.append(FindMatch(
                    location=f"줄 {line_no}",
                    snippet=_snippet(text, m.start(), m.end()),
                    kind="plain",
                    start=m.start(),
                    end=m.end(),
                ))
                if len(found) >= 500:
                    return found
            return found

        hwp_split = getattr(self.host, "_hwp_split", None)
        tp = hwp_split.widget(1) if (hwp_split is not None and hwp_split.count() > 1) else getattr(self.host, "text_preview", None)
        if tp is not None and tp.isVisible():
            text = tp.toPlainText()
            for m in pattern.finditer(text):
                line_no = text.count("\n", 0, m.start()) + 1
                found.append(FindMatch(
                    location=f"줄 {line_no}",
                    snippet=_snippet(text, m.start(), m.end()),
                    kind="plain",
                    start=m.start(),
                    end=m.end(),
                ))
                if len(found) >= 500:
                    return found
        return found

    def search(self) -> None:
        pat = self._pattern()
        self.matches = self._collect_matches(pat) if pat else []
        rich = getattr(self.host, "rich", None)
        if rich is not None and getattr(rich, "match", None) is not None:
            rich.match.setSearchString(self.query_edit.text())

        with QSignalBlocker(self.results):
            self.results.clear()
            for i, match in enumerate(self.matches):
                item = QTreeWidgetItem([match.location, match.snippet])
                item.setData(0, Qt.ItemDataRole.UserRole, i)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked)
                item.setToolTip(1, match.snippet)
                self.results.addTopLevelItem(item)

        self.results.setVisible(bool(self.matches))
        self._current_row = 0 if self.matches else -1
        self._update_count_label()
        self._refresh_checked_count()
        if self.matches:
            self.results.setCurrentItem(self.results.topLevelItem(0))

    def _update_count_label(self) -> None:
        total = len(self.matches)
        if not total:
            self.count_label.setText("0건")
        else:
            suffix = "+" if total >= 500 else ""
            self.count_label.setText(f"{self._current_row + 1}/{total}{suffix}")

    def _checked_indices(self) -> List[int]:
        out: List[int] = []
        for i in range(self.results.topLevelItemCount()):
            it = self.results.topLevelItem(i)
            if it is not None and it.checkState(0) == Qt.CheckState.Checked:
                out.append(i)
        return out

    def _refresh_checked_count(self) -> None:
        checked = len(self._checked_indices())
        edit = getattr(self.host, "doc_editor", None)
        can_replace = bool(edit is not None and edit.document is not None and checked > 0)
        self.btn_apply.setText(f"선택 바꾸기 ({checked}건)")
        self.btn_apply.setEnabled(can_replace)

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        with QSignalBlocker(self.results):
            for i in range(self.results.topLevelItemCount()):
                self.results.topLevelItem(i).setCheckState(0, state)
        self._refresh_checked_count()

    def step(self, delta: int) -> None:
        if not self.matches:
            return
        self._current_row = (self._current_row + delta) % len(self.matches)
        item = self.results.topLevelItem(self._current_row)
        self.results.setCurrentItem(item)
        self.results.scrollToItem(item)
        self.jump_to_match(self.matches[self._current_row])
        self._update_count_label()

    def _on_item_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        idx = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(idx, int) and 0 <= idx < len(self.matches):
            self._current_row = idx
            self.jump_to_match(self.matches[idx])
            self._update_count_label()

    def jump_to_match(self, match: FindMatch) -> None:
        rich = getattr(self.host, "rich", None)
        if match.slide and rich is not None and hasattr(rich, "page"):
            rich.page.setValue(min(max(1, match.slide), rich.page.maximum()))
        if match.kind == "segment":
            edit = getattr(self.host, "doc_editor", None)
            if edit is not None and edit.document is not None:
                edit.selector.setCurrentIndex(match.seg_index)
                text = edit.editor.toPlainText()
                cur = edit.editor.textCursor()
                start_u16 = len(text[:match.start].encode("utf-16-le")) // 2
                end_u16 = start_u16 + len(text[match.start:match.end].encode("utf-16-le")) // 2
                cur.setPosition(start_u16)
                cur.setPosition(end_u16, QTextCursor.MoveMode.KeepAnchor)
                edit.editor.setTextCursor(cur)
                edit.editor.centerCursor()
        elif match.kind == "plain":
            hwp_split = getattr(self.host, "_hwp_split", None)
            tp = hwp_split.widget(1) if (hwp_split is not None and hwp_split.count() > 1) else getattr(self.host, "text_preview", None)
            target = tp if (tp is not None and tp.isVisible()) else (getattr(rich, "source", None) if rich else None)
            if target is not None:
                text = target.toPlainText()
                cur = target.textCursor()
                start_u16 = len(text[:match.start].encode("utf-16-le")) // 2
                end_u16 = start_u16 + len(text[match.start:match.end].encode("utf-16-le")) // 2
                cur.setPosition(start_u16)
                cur.setPosition(end_u16, QTextCursor.MoveMode.KeepAnchor)
                target.setTextCursor(cur)

    def apply_checked_replacements(self) -> int:
        edit = getattr(self.host, "doc_editor", None)
        if edit is None or edit.document is None:
            self._open_multi_replace()
            return 0
        checked = self._checked_indices()
        if not checked:
            return 0
        replacement = self.replace_edit.text()
        by_seg = {}
        for idx in checked:
            m = self.matches[idx]
            if m.kind == "segment":
                by_seg.setdefault(m.seg_index, []).append((m.start, m.end))
        applied = 0
        for seg_idx, spans in by_seg.items():
            original_val = edit._changes.get(seg_idx, edit.document.segments[seg_idx].text)
            updated = original_val
            for start, end in sorted(spans, key=lambda s: s[0], reverse=True):
                updated = updated[:start] + replacement + updated[end:]
                applied += 1
            if updated == edit.document.segments[seg_idx].text:
                edit._changes.pop(seg_idx, None)
            else:
                edit._changes[seg_idx] = updated
        if by_seg:
            cur_idx = edit.selector.currentIndex()
            edit._select(cur_idx)
            edit._status()
            if hasattr(edit, "refresh_structured_views"):
                edit.refresh_structured_views()
            if hasattr(self.host, "preview_draft"):
                self.host.preview_draft()
        self.search()
        return applied
