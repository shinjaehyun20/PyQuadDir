"""Review file collections and document changes in the default Qt UI."""
from datetime import datetime
from difflib import SequenceMatcher
from html import escape
from pathlib import Path

from PyQt6.QtCore import Qt, QSignalBlocker
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget, QMessageBox, QPushButton,
    QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from pyquaddir_work import compare, families, path_key, version

ROLE = Qt.ItemDataRole.UserRole
SECTIONS = ["임시 보관함", "문서 버전", "저장한 검색", "태그", "최근 작업", "이력·휴지통"]


def button(layout, label, clicked, primary=False):
    b = QPushButton(label)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: clicked())
    if primary:
        b.setObjectName("Primary")
    layout.addWidget(b)
    return b


def theme(win):
    ink, base, alt, edge = (("#f3f6ff", "#142135", "#192c44", "#445c76") if win.dark_mode else
                            ("#16304a", "#ffffff", "#f1f5fa", "#bbcbdc"))
    return """
        QTreeWidget, QListWidget, QTextBrowser {color:%s;background:%s;alternate-background-color:%s;
           border:1px solid %s;border-radius:6px;selection-color:white;selection-background-color:#205bc5;}
        QTreeWidget::item {padding:5px 2px;}
        QListWidget::item {padding:10px 7px;}
        QPushButton {color:%s;background:%s;padding:5px 10px;border:1px solid %s;border-radius:5px;}
        QPushButton#Primary, QPushButton:hover {color:white;background:#205bc5;border-color:#205bc5;}
        QPushButton:disabled {color:#8394a8;}
        QTextBrowser {padding:10px;}
        QComboBox {min-height:26px;}
    """ % (ink, base, alt, edge, ink, base, edge)


def plain(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setMinimumWidth(0)
    return label


def highlight(a, b):
    parts = [[], []]
    for kind, x, y, u, v in SequenceMatcher(None, a, b).get_opcodes():
        for i, value in enumerate((a[x:y], b[u:v])):
            text = escape(value).replace("\n", "<br>").replace(" ", "&nbsp;")
            if kind != "equal":
                bg = "#ffc6cc" if not i else "#a2ebcd"
                text = f'<span style="background:{bg};color:#142135">{text}</span>'
            parts[i].append(text)
    return ["".join(side) for side in parts]


class Comparison(QDialog):
    def __init__(self, parent, win, paths):
        super().__init__(parent)
        self.win, self.paths = win, list(map(Path, paths))
        self.setWindowTitle("문서 본문 비교")
        self.setStyleSheet(theme(win))
        self.resize(1020, 680)
        box = QVBoxLayout(self)
        tools = QHBoxLayout()
        box.addLayout(tools)
        self.status = plain("")
        tools.addWidget(self.status, 1)
        button(tools, "좌우 전환", self.swap)
        button(tools, "이전", lambda: self.step(-1))
        button(tools, "다음", lambda: self.step(1), True)
        split = QSplitter(Qt.Orientation.Vertical)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setColumnCount(3)
        self.tree.setColumnWidth(0, 100)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        split.addWidget(self.tree)
        sides = QSplitter()
        self.sides = []
        for _ in range(2):
            pane = QTextBrowser()
            pane.setOpenLinks(False)
            pane.setOpenExternalLinks(False)
            self.sides.append(pane)
            sides.addWidget(pane)
        split.addWidget(sides)
        split.setSizes([235, 345])
        box.addWidget(split, 1)
        foot = QHBoxLayout()
        box.addLayout(foot)
        foot.addWidget(plain("본문과 셀 값 기준입니다. 이미지·서식·레이아웃 차이는 비교하지 않습니다."), 1)
        button(foot, "닫기", self.reject)
        self.tree.currentItemChanged.connect(self.display)
        self.load()

    def load(self):
        a, b = self.paths
        self.tree.clear()
        for side in self.sides:
            side.clear()
        self.tree.setHeaderLabels(["변경", a.name, b.name])
        for i, p in enumerate(self.paths, 1):
            self.tree.headerItem().setToolTip(i, str(p))
        self.status.setText("본문을 비교하는 중…")
        self.win.jobs.start(self, "compare", lambda stop, emit: compare(a, b, stop), None, self.ready, self.status.setText)

    def ready(self, report):
        before, after, self.changes = report
        counts = {k: 0 for k in ("추가", "삭제", "수정")}
        for index, (kind, old, a, new, b) in enumerate(self.changes):
            counts[kind] += 1
            row = QTreeWidgetItem(self.tree, [kind, old+"   "+a[:70].replace("\n", " "),
                                                new+"   "+b[:70].replace("\n", " ")])
            row.setData(0, ROLE, index)
        summary = "   ·   ".join(f"{k} {n:,}" for k, n in counts.items())
        self.status.setText(f"비교 단위 {before:,} → {after:,}   |   {summary}" if self.changes else
                            "비교한 본문에서 차이를 찾지 못했습니다.")
        if self.changes:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def display(self, item):
        if item is None:
            return
        _, old, a, new, b = self.changes[item.data(0, ROLE)]
        sides = highlight(a[:24000], b[:24000])
        for widget, title, body, text in zip(self.sides, (old, new), (a, b), sides):
            extra = "<p>앞 24,000자만 표시합니다.</p>" if len(body) > 24000 else ""
            widget.setHtml(f"<h3>{escape(title or '해당 위치 없음')}</h3><p>{text}</p>{extra}")

    def step(self, amount):
        n = self.tree.topLevelItemCount()
        if n:
            i = self.tree.indexOfTopLevelItem(self.tree.currentItem())
            self.tree.setCurrentItem(self.tree.topLevelItem((i + amount) % n))

    def swap(self):
        self.paths.reverse()
        self.load()

    def done(self, code):
        self.win.jobs.cancel(self)
        super().done(code)


class Collections(QDialog):
    def __init__(self, work, section=0):
        super().__init__(work.win)
        self.work, self.win, self.store = work, work.win, work.store
        self.data = self.store.data
        self.folder = Path(work.page().current_path)
        self.setWindowTitle("파일 작업")
        self.setStyleSheet(theme(self.win))
        if hasattr(self.win, "_apply_native_titlebar"):
            self.win._apply_native_titlebar(self)
        self.resize(1010, 600)
        outer = QVBoxLayout(self)
        layout = QHBoxLayout()
        outer.addLayout(layout, 1)
        self.nav = QListWidget()
        self.nav.addItems(SECTIONS)
        self.nav.setFixedWidth(138)
        layout.addWidget(self.nav)
        main = QVBoxLayout()
        layout.addLayout(main, 1)
        top = QHBoxLayout()
        main.addLayout(top)
        self.title = plain("")
        self.title.setStyleSheet("font-size:16px;font-weight:600;")
        top.addWidget(self.title)
        self.names = QComboBox()
        self.names.setMinimumWidth(168)
        self.names.currentTextChanged.connect(self.choose)
        top.addWidget(self.names)
        self.latest = QCheckBox("최신본만")
        self.latest.toggled.connect(self.fill_versions)
        top.addWidget(self.latest)
        top.addStretch()
        button(top, "새로고침", self.load)
        self.note = plain("")
        main.addWidget(self.note)
        self.tree = QTreeWidget()
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemDoubleClicked.connect(lambda *_: self.work.guard(self.open_item))
        self.tree.itemSelectionChanged.connect(self.selection)
        main.addWidget(self.tree, 1)
        self.detail = plain("")
        self.detail.setMaximumHeight(55)
        main.addWidget(self.detail)
        self.actions = QHBoxLayout()
        main.addLayout(self.actions)
        footer = QHBoxLayout()
        outer.addLayout(footer)
        footer.addWidget(plain("Ctrl 키로 여러 항목을 선택할 수 있습니다."), 1)
        button(footer, "복사·이동 대기열", self.show_queue)
        button(footer, "닫기", self.reject)
        self.groups = {}
        self.nav.currentRowChanged.connect(self.load)
        self.nav.setCurrentRow(section)
        QShortcut(QKeySequence("F5"), self, activated=self.load)

    def show_queue(self):
        self.accept()
        self.work.queue.show()

    def choose(self, key):
        if self.nav.currentRow() == 0 and key in self.data["baskets"]:
            self.data["current"] = key
            self.work.save()
            self.work.update_stash_badge()
        self.load()

    def add(self, columns, value, parent=None):
        row = QTreeWidgetItem(parent if parent is not None else self.tree, list(columns))
        row.setData(0, ROLE, value)
        for i, text in enumerate(columns):
            row.setToolTip(i, text)
        return row

    def paths(self):
        return [v for row in self.tree.selectedItems() if isinstance(v := row.data(0, ROLE), str)]

    def selection(self):
        selected = self.paths()
        self.detail.setText(selected[0] if len(selected) == 1 else f"{len(selected)}개 선택" if selected else "")

    def load(self):
        self.win.jobs.cancel(self, "versions")
        section = self.nav.currentRow()
        self.title.setText(SECTIONS[section])
        self.tree.clear()
        self.tree.setRootIsDecorated(section == 1)
        self.names.setVisible(section in (0, 3))
        self.latest.setVisible(section == 1)
        self.detail.clear()
        while self.actions.count():
            widget = self.actions.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        def action(title, fn, main=False):
            button(self.actions, title, lambda: self.work.guard(fn), main)
        def options(names, default):
            with QSignalBlocker(self.names):
                self.names.clear()
                self.names.addItems(names)
                self.names.setCurrentText(default)
        headers = ["파일", "위치", "태그"]
        rows = []
        if section == 0:
            options(list(self.data["baskets"]), self.data["current"])
            rows = self.data["baskets"][self.data["current"]]
            self.note.setText("기존 파일은 원래 폴더에 그대로 유지됩니다. 선택하지 않으면 보관함 전체가 대상입니다.")
            action("새 보관함", self.new_basket)
            action("보관함 삭제", self.delete_basket)
            action("선택 제외", self.remove)
            action("복사", self.copy)
            action("ZIP 압축", self.archive)
            action("비교", self.compare)
            action("찾기·바꾸기", self.replace, True)
        elif section == 1:
            headers = ["파일 그룹 / 버전", "수정일", "판본"]
            self.note.setText(f"{self.folder}  ·  버전 번호순으로 정렬합니다. 승인본은 직접 지정하세요.")
            self.detail.setText("버전을 확인하는 중…")
            hidden, folder = self.win.show_hidden_files, self.folder
            self.win.jobs.start(self, "versions", lambda stop, emit: families(folder, stop, hidden),
                                None, self.loaded_versions, self.detail.setText)
            action("모두 펼치기", self.tree.expandAll)
            action("모두 접기", self.tree.collapseAll)
            action("최신본 지정", lambda: self.mark("latest"))
            action("승인본 지정", lambda: self.mark("approved"))
            action("다음 버전", self.next_version)
            action("이전 판과 비교", self.compare, True)
        elif section == 2:
            headers = ["검색 이름", "기준 폴더", "조건"]
            self.note.setText("Ctrl+F에서 조건을 저장하세요. 열 때마다 해당 폴더를 다시 검색합니다.")
            for name, entry in self.data["searches"].items():
                labels = dict(name="이름", content="본문", extension="확장자", minimum="최소", maximum="최대",
                              since="시작", until="종료")
                opts = entry["options"]
                term = " · ".join([("폴더", "하위 포함", "선택 항목")[opts["scope"]]] +
                                   [f"{labels[k]} {v}" for k, v in opts.items() if v and k in labels])
                self.add([name, entry["root"], term or "전체"], name)
            action("목록에서 삭제", self.remove)
            action("다시 검색", self.open_item, True)
        elif section in (3, 4):
            if section == 3:
                options(["전체", *self.work.colors], self.names.currentText() or "전체")
                rows = [p for p, tag in self.data["tags"].items() if self.names.currentText() in ("전체", tag)]
                self.note.setText("파일을 우클릭해 태그를 지정합니다. 파일 내용은 바뀌지 않습니다.")
                action("태그 지우기", self.remove)
            else:
                headers = ["파일", "위치", "최근 사용"]
                rows = self.data["recent"]
                self.note.setText("이 앱에서 연 파일과 저장한 파일을 최근 순서대로 표시합니다.")
                action("기록 지우기", self.remove)
            action("임시 보관함에 담기", lambda: self.work.add(self.paths()))
            action("폴더에서 보기", self.open_item, True)
        else:
            headers = ["작업", "대상", "작업일"]
            self.note.setText("변경 후 대상이 달라졌거나 백업이 손상된 경우 복구를 중단합니다.")
            for index, entry in enumerate(self.data["history"]):
                name = entry["kind"] + (" · 복구됨" if entry.get("done") else "")
                paths = entry.get("pairs", [])
                label = entry.get("path") or paths[0][0]
                if len(paths) > 1:
                    label += f" 외 {len(paths)-1}개"
                row = self.add([name, label, entry["time"]], index)
                row.setToolTip(1, entry.get("backup") or "\n".join(x[1] for x in paths))
            action("선택한 작업 복구", self.recover, True)
        self.tree.setHeaderLabels(headers)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setColumnWidth(0, 375 if section == 1 else 245)
        self.actions.addStretch()
        for path in rows:
            tag = self.data["tags"].get(path, "")
            label = self.data.get("used", {}).get(path, "") if section == 4 else tag
            row = self.add([Path(path).name, str(Path(path).parent), label], path)
            if tag in self.work.colors:
                row.setForeground(2, QColor(self.work.colors[tag]))
        if section != 1:
            self.detail.setText(f"{self.tree.topLevelItemCount()}개")

    def loaded_versions(self, groups):
        self.groups = groups
        self.fill_versions()

    def fill_versions(self):
        if self.nav.currentRow() != 1:
            return
        self.tree.clear()
        for group, rows in self.groups.items():
            title = version(rows[0].path)[0] + group[1]
            latest = self.marked(rows, "latest") or rows[0]
            approved = self.marked(rows, "approved")
            warning = "수정일 확인" if rows[0].time < max(r.time for r in rows) else ""
            marks = self.data["marks"].get(self.mark_key(rows), {})
            if marks.get("approved") and not approved:
                warning = "승인본 재확인"
            elif marks.get("latest") and not self.marked(rows, "latest"):
                warning = "최신본 재확인"
            parent = self.add([title, f"{len(rows)}개 버전", warning], None)
            if warning:
                parent.setForeground(2, QColor("#dd8d25"))
            for r in ([latest] if self.latest.isChecked() else rows):
                stamp = datetime.fromtimestamp(r.time/1e9).strftime("%Y-%m-%d %H:%M")
                labels = []
                if r == latest:
                    labels.append("최신" if self.marked(rows, "latest") else "최신 후보")
                if r == approved:
                    labels.append("승인")
                self.add([r.path.name, stamp, " · ".join(labels)], str(r.path), parent)
            parent.setExpanded(True)
        self.detail.setText(f"{len(self.groups)}개 그룹 · 판본 지정 버튼을 다시 누르면 해제됩니다.")

    def mark_key(self, rows):
        return path_key(self.folder / (version(rows[0].path)[0] + rows[0].path.suffix))

    def marked(self, rows, key):
        item = self.data["marks"].get(self.mark_key(rows), {}).get(key)
        return next((r for r in rows if r.marker() == item), None)

    def one(self):
        paths = self.paths()
        if len(paths) != 1:
            raise ValueError("파일을 한 개 선택하세요.")
        return paths[0]

    def family(self, path):
        return next(rows for rows in self.groups.values() if any(str(r.path) == path for r in rows))

    def mark(self, key):
        path = self.one()
        rows = self.family(path)
        item = next(r for r in rows if str(r.path) == path)
        info = item.path.stat()
        if (item.time, item.size) != (info.st_mtime_ns, info.st_size):
            raise ValueError("문서가 변경되었습니다. 새로고침 후 다시 지정하세요.")
        mark = self.data["marks"].setdefault(self.mark_key(rows), {})
        mark[key] = None if mark.get(key) == item.marker() else item.marker()
        self.store.save()
        self.fill_versions()

    def next_version(self):
        self.work.next_version(self.one(), self)

    def compare(self):
        paths = self.paths()
        if self.nav.currentRow() == 1:
            if len(paths) == 1:
                rows = self.family(paths[0])
                i = next(i for i, r in enumerate(rows) if str(r.path) == paths[0])
                if i+1 >= len(rows):
                    raise ValueError("이전 판이 없습니다.")
                paths.insert(0, str(rows[i+1].path))
            elif len(paths) == 2:
                paths.sort(key=lambda p: version(p)[1])
        self.work.compare(paths or self.targets(), self)

    def new_basket(self):
        name, ok = QInputDialog.getText(self, "새 보관함", "업무 이름")
        if ok and name.strip():
            self.data["current"] = name.strip()
            self.data["baskets"].setdefault(name.strip(), [])
            self.store.save()
            self.work.update_stash_badge()
            self.load()

    def delete_basket(self):
        name = self.data["current"]
        if name == "기본":
            raise ValueError("기본 보관함은 유지합니다. 항목을 선택해 제외하세요.")
        if QMessageBox.question(self, "보관함 삭제", f"‘{name}’ 보관함만 삭제할까요? 기존 파일은 유지됩니다.") == QMessageBox.StandardButton.Yes:
            self.data["baskets"].pop(name)
            self.data["current"] = "기본"
            self.store.save()
            self.work.update_stash_badge()
            self.load()

    def remove(self):
        n = self.nav.currentRow()
        if n == 4:
            self.data["recent"].clear()
            self.data["used"] = {}
        for path in self.paths():
            if n == 0:
                self.data["baskets"][self.data["current"]].remove(path)
            elif n == 2:
                self.data["searches"].pop(path, None)
            elif n == 3:
                self.data["tags"].pop(path, None)
        self.store.save()
        if n == 0:
            self.work.update_stash_badge()
        if n == 3:
            self.win.refresh_all_panes()
        self.load()

    def targets(self):
        paths = self.paths() or self.data["baskets"][self.data["current"]]
        if not paths:
            raise ValueError("임시 보관함이 비어 있습니다.")
        return paths

    def copy(self):
        paths = self.targets()
        folder = QFileDialog.getExistingDirectory(self, "복사할 위치", str(self.folder))
        if folder:
            self.accept()
            self.work.queue.enqueue(paths, folder, "copy")

    def archive(self):
        paths = self.targets()
        filename, _ = QFileDialog.getSaveFileName(self, "ZIP으로 압축", str(self.folder / "자료.zip"), "ZIP (*.zip)")
        if filename:
            self.accept()
            self.work.archive(paths, filename)

    def replace(self):
        paths = self.targets()
        self.accept()
        self.win.open_replace(paths)

    def open_item(self):
        if self.nav.currentRow() == 5 or len(self.paths()) != 1:
            return
        path = self.paths()[0]
        if self.nav.currentRow() == 2:
            self.accept()
            self.work.start_search(path)
        else:
            self.accept()
            self.work.reveal(path)

    def recover(self):
        selected = self.tree.selectedItems()
        if len(selected) != 1:
            raise ValueError("복구할 작업을 하나 선택하세요.")
        record = self.data["history"][selected[0].data(0, ROLE)]
        if record.get("done"):
            raise ValueError("이미 복구한 작업입니다.")
        paths = record.get("pairs", [])
        detail = record.get("path") or "\n".join(f"{new} → {old}" for old, new, stamp in paths[:5])
        if QMessageBox.question(self, "이전 상태로 복구", f"{detail}\n\n선택한 작업을 되돌릴까요?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.accept()
            self.work.recover(record)

    def done(self, code):
        self.win.jobs.cancel(self)
        super().done(code)
