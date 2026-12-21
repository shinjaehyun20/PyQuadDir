"""Shared Qt dialog for searching drafts, selected files and folders."""
from html import escape
from pathlib import Path
from threading import Event

from PyQt6.QtCore import Qt, QSignalBlocker
from PyQt6.QtGui import QKeySequence, QShortcut, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)
from pyquaddir_replace import (Matcher, Query, Result, apply_file, candidates,
                                 edited_values, inspect_file, restore)

CHECK = Qt.CheckState
KEY = Qt.ItemDataRole.UserRole


def _short(text):
    return text[:160].replace("\n", " ↵ ").replace("\t", " ⇥ ") + ("…" if len(text) > 160 else "")


def _select(editor, hit):
    editor.selector.setCurrentIndex(hit.key)
    text = editor.editor.toPlainText()
    cursor = editor.editor.textCursor()
    start = len(text[:hit.start].encode("utf-16-le")) // 2
    cursor.setPosition(start)
    cursor.setPosition(start + len(hit.old.encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
    editor.editor.setTextCursor(cursor)
    editor.editor.centerCursor()


def _draft_update(editor, changes, index):
    editor._changes = {i: value for i, value in changes.items() if value != editor.document.segments[i].text}
    editor.selector.setCurrentIndex(index)
    editor._select(index)
    editor._status()
    editor._host.preview_draft()


class ReplaceDialog(QDialog):
    def __init__(self, parent, win, roots, *, editor=None, replace=True, initial="", from_view=False):
        super().__init__(parent)
        self.setWindowTitle("문서에서 찾기 및 바꾸기")
        self.resize(960, 660)
        self.win, self.jobs = win, win.jobs
        self.roots = list(map(Path, roots))
        self.editor = editor if editor and editor.document else None
        self.viewer = parent if from_view else None
        self.changed = False
        self.busy = ""
        self.history = []
        self.rows = []
        self.items = []
        self.files = []
        self.selected = {}
        self.stop = Event()
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(9)

        def row():
            line = QHBoxLayout()
            box.addLayout(line)
            return line

        def button(line, title, fn):
            btn = QPushButton(title)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda: fn())
            line.addWidget(btn)
            return btn

        scope = row()
        target = self.roots[0].name or str(self.roots[0])
        if len(roots) > 1:
            target += f" 외 {len(roots)-1}개"
        self.scope = QLabel(("편집 중인 초안  ·  " if self.editor else "검색 대상  ·  ") + target)
        self.scope.setTextFormat(Qt.TextFormat.PlainText)
        self.scope.setStyleSheet("font-size:14px;font-weight:600;")
        self.scope.setMinimumWidth(0)
        self.scope.setToolTip("\n".join(map(str, self.roots[:30])))
        scope.addWidget(self.scope, 1)
        self.recurse = QCheckBox("하위 폴더 포함")
        self.recurse.setVisible(not from_view)
        scope.addWidget(self.recurse)
        self.case = QCheckBox("대소문자 구분")
        self.regex = QCheckBox("정규식")
        self.regex.setToolTip(r"예시  문서(\d+)  →  자료\1   ·   빈 문자열을 찾는 패턴은 제외합니다.")
        self.mode = QCheckBox("바꾸기")
        self.mode.setChecked(replace)
        for control in (self.case, self.regex, self.mode):
            scope.addWidget(control)
        line = row()
        self.find = QLineEdit(initial)
        self.find.setPlaceholderText("찾을 내용")
        self.find.setAccessibleName("찾을 내용")
        self.find.setClearButtonEnabled(True)
        self.find.setMaxLength(2048)
        line.addWidget(self.find, 1)
        self.to = QLineEdit()
        self.to.setMaxLength(4096)
        self.to.setPlaceholderText("바꿀 내용  ·  비우면 삭제")
        self.to.setAccessibleName("바꿀 내용")
        self.to.setClearButtonEnabled(True)
        line.addWidget(self.to, 1)
        self.search = button(line, "찾기", self.run)
        self.search.setObjectName("PrimaryFind")
        self.prev = button(line, "이전", lambda: self.step(-1))
        self.next = button(line, "다음", lambda: self.step(1))
        self.cancel = button(line, "중지", self.cancel_work)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(self.status)
        split = QSplitter(Qt.Orientation.Vertical)
        box.addWidget(split, 1)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["파일 / 위치", "찾은 내용", "바꿀 내용"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(0, 340)
        for column in (1, 2):
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setMinimumHeight(130)
        self.tree.setIndentation(19)
        self.tree.setAccessibleName("파일별 검색 결과와 변경 선택")
        split.addWidget(self.tree)
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(False)
        self.preview.setOpenLinks(False)
        self.preview.setMinimumHeight(98)
        split.addWidget(self.preview)
        split.setSizes([280, 160])
        actions = row()
        self.all = button(actions, "모두 선택", lambda: self.mark(True))
        self.none = button(actions, "선택 해제", lambda: self.mark(False))
        self.locate = button(actions, "본문에서 보기", self.locate_item)
        self.locate.setVisible(bool(self.editor or (from_view and self.roots[0].suffix.lower() != ".hwp")))
        self.tree.itemDoubleClicked.connect(lambda item, col: self.locate_item() if item.parent() else None)
        actions.addStretch()
        self.overwrite = QCheckBox("백업 후 원본 변경")
        self.overwrite.setToolTip("원본 폴더의 .pyquaddir-backups에 변경 전 파일을 보관합니다.")
        actions.addWidget(self.overwrite)
        self.undo = button(actions, "실행 취소", self.revert)
        self.undo.setToolTip("이 창에서 마지막으로 바꾼 원본이나 초안을 복구합니다.")
        self.one = button(actions, "하나 바꾸기", lambda: self.apply(True))
        self.apply_all = button(actions, "선택 바꾸기", lambda: self.apply(False))
        self.apply_all.setObjectName("ApplyChanges")
        foot = row()
        self.help = QLabel()
        self.help.setWordWrap(True)
        foot.addWidget(self.help, 1)
        button(foot, "닫기", self.reject)
        self.setStyleSheet("""
            QPushButton {padding:5px 10px;min-height:17px;}
            QPushButton#PrimaryFind:enabled, QPushButton#ApplyChanges:enabled {
                background:#215dcb;color:white;border:1px solid #215dcb;border-radius:5px;}
            QPushButton#PrimaryFind:hover, QPushButton#ApplyChanges:hover {background:#174ba8;}
            QLineEdit {min-height:27px;padding:1px 5px;}
            QTreeWidget::item {padding:4px 0;}
        """)
        dark = getattr(win, "dark_mode", False)
        normal, alternate, border, ink = (("#142035", "#192940", "#465c7a", "#f0f5ff") if dark else
                                          ("#ffffff", "#f2f6fa", "#bac7d6", "#132b43"))
        self.setStyleSheet(self.styleSheet() + """
            QTreeWidget {background:%s;alternate-background-color:%s;border:1px solid %s;color:%s;
                         selection-background-color:#215dcb;selection-color:white;}
            QCheckBox {border-radius:4px;padding:4px 6px;border:1px solid %s;}
            QCheckBox:checked {background:#1c5abc;color:white;border:1px solid #1c5abc;}
            QPushButton {border-radius:4px;color:%s;background:%s;border:1px solid %s;}
            QPushButton:hover {background:#245dc0;color:white;}
            QPushButton:disabled {color:#8795ab;background:transparent;}
        """ % (normal, alternate, border, ink, border, ink, normal, border))
        self.preview.setStyleSheet(f"background:{normal};color:{ink};border:1px solid {border};padding:8px;")
        if hasattr(win, "_apply_native_titlebar"):
            win._apply_native_titlebar(self)
        for field in (self.find, self.to):
            field.textChanged.connect(self.reset)
            field.returnPressed.connect(self.run)
        for field in (self.mode, self.recurse, self.regex, self.case):
            field.toggled.connect(self.reset)
        self.overwrite.toggled.connect(self.controls)
        self.tree.currentItemChanged.connect(self.show_hit)
        self.tree.itemChanged.connect(self.checked)
        for seq, fn in (("F3", lambda: self.step(1)), ("Shift+F3", lambda: self.step(-1)),
                        ("Ctrl+H", lambda: self.switch(True)), ("Ctrl+F", lambda: self.switch(False))):
            QShortcut(QKeySequence(seq), self, activated=fn)
        self.reset()
        self.find.setFocus()
        self.find.selectAll()

    def switch(self, replace):
        if not self.busy:
            self.mode.setChecked(replace)
            self.find.setFocus()
            self.find.selectAll()

    def reset(self):
        if self.busy:
            return
        self.rows.clear()
        self.items.clear()
        self.files.clear()
        self.selected.clear()
        with QSignalBlocker(self.tree):
            self.tree.clear()
        self.preview.clear()
        self.status.setText("찾을 내용을 입력하고 Enter를 누르세요. 파일명에 마우스를 올리면 경로가 보입니다.")
        self.controls()

    def controls(self):
        edit = self.mode.isChecked()
        enabled = not self.busy
        self.to.setVisible(edit)
        self.tree.setColumnHidden(2, not edit)
        for widget in (self.find, self.to, self.case, self.regex, self.mode, self.recurse,
                       self.search, self.overwrite, self.tree):
            widget.setEnabled(enabled)
        self.cancel.setVisible(not enabled)
        self.cancel.setEnabled(not self.stop.is_set())
        self.overwrite.setVisible(edit and not self.editor)
        for widget in (self.all, self.none, self.one, self.apply_all):
            widget.setVisible(edit)
            widget.setEnabled(enabled and bool(self.items))
        self.undo.setEnabled(enabled and bool(self.history))
        for widget in (self.prev, self.next):
            widget.setEnabled(enabled and bool(self.items))
        self.help.setText("결과를 선택해 앞뒤 문맥을 확인하세요. F3 / Shift+F3으로 이동합니다." if not edit else
                          "편집 중인 초안에 반영합니다. 파일 저장은 편집기에서 진행하세요." if self.editor else
                          "원본을 변경합니다. 이 창에서 실행 취소할 수 있으며 백업은 폴더에 남습니다." if self.overwrite.isChecked() else
                          "원본을 유지하고 같은 폴더에 ‘파일명_수정’ 사본을 만듭니다.")
        self.count()

    def cancel_work(self):
        self.stop.set()
        self.cancel.setEnabled(False)
        self.status.setText("현재 파일을 처리한 뒤 중지합니다.")

    def done(self, result):
        if self.busy:
            self.cancel_work()
            return
        super().done(result)

    def failed(self, reason):
        self.busy = ""
        self.controls()
        self.status.setText(str(reason))

    def run(self):
        if self.busy:
            return
        self.reset()
        replace = self.mode.isChecked()
        query = Query(self.find.text(), self.to.text() if replace else "", self.case.isChecked(), self.regex.isChecked())
        try:
            match = Matcher(query)
        except ValueError as exc:
            self.failed(exc)
            return
        self.busy = "scan"
        self.stop = stop = Event()
        self.controls()
        roots, recursive = self.roots, self.recurse.isChecked()
        draft = (self.editor.document, dict(self.editor._changes)) if self.editor else None
        self.status.setText("문서 본문을 읽는 중…")
        active = getattr(getattr(self.win, "inspector_pane", None), "doc_editor", None)
        draft_path = active.document.path if active and active.document and not draft else None

        def scan(cancel, emit):
            processed = skipped = total = 0
            for path, error in candidates(roots, recursive, stop):
                if processed >= 50000:
                    return processed, skipped, "5만 개 확인 한도에 도달했습니다. 범위를 좁혀 주세요."
                if stop.is_set() or cancel.is_set():
                    break
                processed += 1
                try:
                    if error:
                        raise ValueError(error)
                    if path == draft_path:
                        raise ValueError("편집 중인 문서입니다. 본문 편집 창에서 바꾸세요.")
                    result = inspect_file(path, match, draft, stop)
                    if stop.is_set():
                        break
                    if total + len(result.hits) > 15000:
                        return processed - 1, skipped, "결과 한도에 도달했습니다. 검색 범위를 좁혀 주세요."
                    total += len(result.hits)
                    if result.hits or (result.note and (len(roots) == 1 and path == roots[0] or "범위" in result.note)):
                        emit(result)
                except Exception as exc:
                    skipped += 1
                    emit(Result(path, b"", [], str(exc)))
                if processed % 25 == 0:
                    emit(processed)
            return processed, skipped, "중지됨" if stop.is_set() else ""

        self.jobs.start(self, "find", scan, self.receive, self.finished_scan, self.failed)

    def receive(self, value):
        if isinstance(value, int):
            self.status.setText(f"{value:,}개 파일 확인 중…")
        else:
            self.rows.append(value)

    def finished_scan(self, report):
        processed, skipped, note = report
        self.busy = ""
        edit = self.mode.isChecked()
        with QSignalBlocker(self.tree):
            for index, result in enumerate(self.rows):
                parent = QTreeWidgetItem(self.tree, [result.path.name, f"{len(result.hits):,}건", result.note])
                self.files.append(parent)
                parent.setToolTip(0, str(result.path))
                parent.setData(0, KEY, (index, -1))
                font = parent.font(0)
                font.setBold(True)
                parent.setFont(0, font)
                selected = set()
                for j, hit in enumerate(result.hits):
                    child = QTreeWidgetItem(parent, [hit.label, _short(hit.old), hit.reason or _short(hit.new) or "(삭제)"])
                    child.setData(0, KEY, (index, j))
                    self.items.append(child)
                    if edit and not hit.reason and hit.old != hit.new:
                        child.setCheckState(0, CHECK.Checked)
                        selected.add(j)
                self.selected[index] = selected
                if selected:
                    parent.setCheckState(0, CHECK.Checked)
                parent.setExpanded(len(self.rows) == 1 or len(self.items) <= 20)
        self.status.setText(f"{processed:,}개 확인   ·   {sum(bool(r.hits) for r in self.rows)}개 파일에서 "
                            f"{len(self.items):,}건 발견   ·   {skipped}개 건너뜀   {note}")
        if self.items:
            self.tree.setCurrentItem(self.items[0])
        elif self.files:
            self.tree.setCurrentItem(self.files[0])
        self.controls()

    def checked(self, item, column):
        if column != 0:
            return
        i, j = item.data(0, KEY)
        with QSignalBlocker(self.tree):
            if j < 0:
                self.mark_file(i, item.checkState(0) == CHECK.Checked)
            else:
                method = self.selected[i].add if item.checkState(0) == CHECK.Checked else self.selected[i].discard
                method(j)
                total = sum(not h.reason and h.old != h.new for h in self.rows[i].hits)
                self.files[i].setCheckState(0, CHECK.Unchecked if not self.selected[i] else
                                            CHECK.Checked if len(self.selected[i]) == total else CHECK.PartiallyChecked)
        self.count()

    def mark_file(self, i, on):
        parent = self.files[i]
        state = CHECK.Checked if on else CHECK.Unchecked
        self.selected[i].clear()
        for j, hit in enumerate(self.rows[i].hits):
            if not hit.reason and hit.old != hit.new:
                parent.child(j).setCheckState(0, state)
                if on:
                    self.selected[i].add(j)
        if parent.data(0, Qt.ItemDataRole.CheckStateRole) is not None:
            parent.setCheckState(0, state)

    def mark(self, on):
        with QSignalBlocker(self.tree):
            for i in range(len(self.rows)):
                self.mark_file(i, on)
        self.count()

    def count(self):
        total = sum(map(len, self.selected.values()))
        self.apply_all.setText(f"선택 {total:,}건 바꾸기")
        self.apply_all.setEnabled(not self.busy and total > 0)
        self.all.setEnabled(not self.busy and bool(self.items))
        self.none.setEnabled(not self.busy and bool(total))
        item = self.tree.currentItem()
        self.locate.setEnabled(False)
        self.one.setEnabled(False)
        if item and item.parent() and not self.busy:
            i, j = item.data(0, KEY)
            h = self.rows[i].hits[j]
            self.one.setEnabled(not h.reason and h.old != h.new)
            self.locate.setEnabled(bool(self.editor and not h.reason) or
                                   bool(self.viewer and not self.changed and not self.editor and
                                        (not h.reason or self.roots[0].suffix.lower() in (".xlsx", ".xlsm"))))

    def step(self, amount):
        if self.busy or not self.items:
            return
        item = self.tree.currentItem()
        index = self.items.index(item) if item in self.items else -1
        target = self.items[(index + amount) % len(self.items)]
        target.parent().setExpanded(True)
        self.tree.setCurrentItem(target)
        self.tree.scrollToItem(target)

    def locate_item(self):
        item = self.tree.currentItem()
        if item and item.parent():
            i, j = item.data(0, KEY)
            h = self.rows[i].hits[j]
            if self.editor and not h.reason:
                _select(self.editor, h)
                self.accept()
            elif self.viewer and not self.editor and not self.changed:
                view = self.viewer.rich
                if view and view.kind == "book":
                    from pyquaddir_sheets import position
                    part, address = h.key
                    index = next((n for n, s in enumerate(view.sheets) if s.part == part), None)
                    if index is None:
                        return
                    view.tabs.setCurrentIndex(index)
                    r, c = position(address)
                    view.grid.setCurrentIndex(view.grid.model().index(r-1, c-1))
                elif self.roots[0].suffix.lower() != ".hwp" and not h.reason:
                    edit = self.viewer.doc_editor
                    edit.begin_edit()
                    if (not edit.document or not 0 <= h.key < len(edit.document.segments)
                            or edit.document.segments[h.key].text[h.start:h.end] != h.old):
                        self.status.setText("본문 위치를 확인할 수 없습니다. 다시 검색하세요.")
                        return
                    _select(edit, h)
                else:
                    return
                self.accept()

    def show_hit(self, item):
        if not item or item.data(0, KEY) is None:
            return
        self.count()
        i, j = item.data(0, KEY)
        result = self.rows[i]
        if j < 0:
            self.preview.setPlainText(f"{result.path}\n{result.note}")
            return
        h = result.hits[j]
        def snippet(value, color):
            prefix = escape(h.left).replace("\n", "<br>").replace(" ", "&nbsp;")
            suffix = escape(h.right).replace("\n", "<br>").replace(" ", "&nbsp;")
            return prefix + f'<b style="background:{color};color:#142339">' + escape(value[:2048]).replace("\n", "<br>").replace(" ", "&nbsp;") + ("…" if len(value) > 2048 else "") + "</b>" + suffix
        before = snippet(h.old, "#ffe49a")
        after = snippet(h.new or "〔삭제〕", "#acf0d1")
        title = "변경 전" if self.mode.isChecked() else "찾은 문구"
        html = f"<b>{escape(result.path.name)}　·　{escape(h.label)}</b><p>{title}　{before}</p>"
        if self.mode.isChecked() and not h.reason:
            html += f"<p>변경 후　{after}</p>"
        if h.reason or result.note:
            html += f"<p>{escape(h.reason or result.note)}</p>"
        self.preview.setHtml(html)

    def apply(self, single):
        if self.busy or not self.mode.isChecked():
            return
        chosen = self.selected
        if single:
            item = self.tree.currentItem()
            if not item or not item.parent():
                return
            i, j = item.data(0, KEY)
            chosen = {i: {j}}
        group = [(self.rows[i], [self.rows[i].hits[j] for j in sorted(ids)]) for i, ids in chosen.items() if ids]
        if not group:
            return
        if self.editor:
            old = dict(self.editor._changes)
            doc = self.editor.document
            values = {i: old.get(i, node.text) for i, node in enumerate(doc.segments)}
            try:
                edits = edited_values(values, group[0][1])
            except ValueError as exc:
                self.failed(exc)
                return
            if not self.to.text() and QMessageBox.question(
                    self, "삭제 확인", "선택한 문구를 초안에서 삭제할까요?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            self.history.append((old, self.editor.selector.currentIndex()))
            _draft_update(self.editor, old | edits, next(iter(edits)))
            self.run()
            return
        overwrite = self.overwrite.isChecked()
        if overwrite or not self.to.text():
            mode = "백업을 만들고 원본을 변경합니다." if overwrite else "수정 사본을 만듭니다."
            if not self.to.text():
                mode += " 선택한 문구는 삭제됩니다."
            if overwrite:
                mode += "\n\n" + "\n".join(str(r.path) for r, _ in group[:4])
                if len(group) > 4:
                    mode += f"\n외 {len(group) - 4}개"
            if QMessageBox.question(self, "변경 확인", f"{len(group)}개 파일에서 {sum(len(v) for _, v in group)}건을 바꿉니다.\n{mode}",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        self.write(group, overwrite)

    def revert(self):
        if self.busy or not self.history:
            return
        if self.editor:
            old, index = self.history.pop()
            _draft_update(self.editor, old, index)
            self.run()
        else:
            self.write(self.history[-1], True, undo=True)

    def write(self, group, overwrite, undo=False):
        self.stop = stop = Event()
        self.busy = "write"
        self.status.setText("백업에서 복구 중…" if undo else "선택한 변경을 저장하는 중…")
        self.controls()

        def perform(cancel, emit):
            saved, issues, messages = [], [], []
            for entry in group:
                if stop.is_set() or cancel.is_set():
                    break
                path = entry.path if undo else entry[0].path
                try:
                    if undo:
                        restore(entry)
                        saved.append(entry)
                        messages.append(f"복구  ·  {path}")
                    else:
                        outcome = apply_file(*entry, overwrite)
                        saved.append(outcome)
                        messages.append(f"저장  ·  {outcome.output}")
                        if outcome.backup:
                            messages.append(f"백업  ·  {outcome.backup}")
                except Exception as exc:
                    issues.append(f"{path.name}  ·  {exc}")
                emit(len(saved) + len(issues))
            return saved, issues, messages

        def finish(report):
            saved, issues, messages = report
            if undo:
                pending = [entry for entry in group if entry not in saved]
                self.history.pop()
                if pending:
                    self.history.append(pending)
            elif overwrite and saved:
                self.history.append(saved)
            work = getattr(self.win, "file_work", None)
            if work and saved:
                work.guard(lambda: work.track_content(saved, undo))
            self.changed |= bool(saved)
            self.busy = ""
            self.reset()
            self.status.setText(f"{len(group)}개 중 {len(saved)}개 {'복구' if undo else '저장'} · 실패 {len(issues)}개"
                                + (" · 중지됨" if stop.is_set() else "") + "   |   새 검색은 Enter")
            with QSignalBlocker(self.tree):
                for line in issues + messages:
                    item = QTreeWidgetItem(self.tree, [line])
                    item.setFirstColumnSpanned(True)
                    item.setToolTip(0, line)
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.preview.setPlainText("\n".join(issues + messages))
            self.preview.verticalScrollBar().setValue(0)

        self.jobs.start(self, "replace", perform,
                        lambda n: self.status.setText(f"{n} / {len(group)}개 처리"), finish, self.failed)
