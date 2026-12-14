"""Exercise Windows release menu actions on disposable files in an isolated Qt run."""

from pathlib import Path
import sys
import traceback

from PyQt6.QtCore import QPoint, QTimer
from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu


DEFAULT_NAMES = ("새 폴더", "새 텍스트 문서.txt", "노트.md", "index.html", "script.py", "run.bat")


def _check(condition, message):
    if not condition:
        raise RuntimeError(message)


def _actions(menu):
    return [action for action in menu.actions() if action.isVisible() and not action.isSeparator()]


def _open_context(tab, snapshot=None):
    found, errors = [], []

    def inspect_popup():
        popup = QApplication.activePopupWidget()
        try:
            _check(isinstance(popup, QMenu), "The tab did not open its Qt context menu")
            found.extend(action.menu() for action in _actions(popup)
                         if action.menu() and "새로 만들기" in action.text())
            if snapshot:
                _check(popup.grab().save(str(snapshot)), "Could not render the context menu")
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            if popup is not None:
                popup.close()

    QTimer.singleShot(30, inspect_popup)
    tab._show_context_menu(QPoint(2, 2))
    _check(not errors, "\n".join(errors))
    _check(len(found) == 1, "Expected one New submenu in the tab context menu")
    return found[0]


def _trigger(action, name, *, cancel=False):
    errors, observed = [], []

    def respond():
        dialog = QApplication.activeModalWidget()
        try:
            _check(isinstance(dialog, QInputDialog), "The menu command did not open a name dialog")
            value = dialog.textValue()
            observed.append(value)
            _check(value == name, f"Unexpected proposed name: {value!r}")
            editor = dialog.findChild(QLineEdit)
            _check(editor is not None and editor.selectedText() == Path(name).stem,
                   "The name should be selected without the extension")
            if cancel:
                dialog.reject()
            else:
                dialog.accept()
        except Exception:
            errors.append(traceback.format_exc())
            if dialog is not None:
                dialog.reject()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(respond)
    timer.start(20)
    try:
        action.trigger()
    finally:
        timer.stop()
    _check(not errors and observed == [name], "Name dialog failed: " + "\n".join(errors))


def wait_for_jobs(win, timeout=6):
    """Drive the actual Qt event loop in isolated tests until delivery is complete."""
    import time
    from PyQt6.QtWidgets import QApplication
    deadline = time.monotonic() + timeout
    while win.jobs.active:
        if time.monotonic() > deadline:
            raise TimeoutError(list(win.jobs.active))
        QApplication.processEvents()
        time.sleep(.002)
    QApplication.processEvents()


def _verify_shared(win, root, snapshot):
    """Use local fixtures only, even when testing a packaged executable."""
    from PyQt6 import sip
    from PyQt6.QtGui import QFontDatabase
    from pyquaddir_shared import SharedFolders
    import pyquaddir_shared as shared

    if snapshot and sys.platform == "win32" and QApplication.platformName() == "offscreen":
        import os
        for font in ("malgun.ttf", "malgunbd.ttf", "segoeui.ttf"):
            QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / font))
    index = root / shared.INDEX
    for n, name in enumerate(("공통 자료", "기획 문서", "공통 자료", "디자인", "주간 보고", "개발 자료")):
        (index / f"target-{n}" / name).mkdir(parents=True)
    wanted = index / "target-1" / "기획 문서"
    old = shared.mount_indexes
    shared.mount_indexes = lambda: [index]
    pane = win.active_pane()
    original = pane.current_tab()
    dialog = None
    try:
        menu = win.overflow.menu()
        menu.aboutToShow.emit()
        next(a for a in menu.actions() if a.text() == "Google Drive 공유 문서함").trigger()
        wait_for_jobs(win)
        dialog = next(d for d in win.findChildren(SharedFolders) if d.isVisible())
        listing = dialog.listing
        labels = [listing.item(i).text() for i in range(listing.count())]
        _check(len(set(labels)) == 6 and not any("target-" in label for label in labels),
               "Expected named and distinct shared folders")
        if snapshot:
            _check(dialog.grab().save(str(snapshot.with_name("shared-folders.png"))), "Shared view capture")
        dialog.query.setText("기획")
        _check(listing.currentItem().text() == wanted.name, "Shared folder filter")
        dialog.new_tab.click()
        wait_for_jobs(win)
        _check(pane.current_tab() is not original and Path(pane.current_path()) == wanted, "Open shared folder")
        pane.close_tab(pane.tab_widget.currentIndex())
        _check(pane.current_tab() is original, "Original tab was not preserved")
    finally:
        shared.mount_indexes = old
        if dialog is not None and not sip.isdeleted(dialog) and not dialog.isHidden():
            dialog.reject()


def _verify_delivery(win, root, snapshot):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QMessageBox, QPushButton
    from pyquaddir_delivery_ui import Delivery
    work = win.file_work
    panes = win.panes[:2]
    source, dest = root / "작업 폴더", root / "납품 폴더"
    source.mkdir()
    dest.mkdir()
    for name, new, old in (("회원가입_v0.10.pptx", b"new", None), ("정책정의서.xlsx", b"edit", b"old"),
                           ("검토의견.hwpx", b"new", None), ("공통 가이드.pdf", b"same", b"same")):
        (source / name).write_bytes(new)
        if old:
            (dest / name).write_bytes(old)
    (dest / "회원가입_v0.09.pptx").write_bytes(b"prior")
    for pane, folder in zip(panes, (source, dest)):
        pane.add_new_tab(str(folder))
    wait_for_jobs(win)
    previous = work.data["delivery"]
    try:
        tab = panes[0].current_tab()
        work.detach(panes[0], tab)
        wait_for_jobs(win)
        floating = next(iter(work.detached))
        _check(tab.isVisible() and tab.stack.currentWidget().isVisible(), "Detached tab hidden")
        if snapshot:
            _check(floating.grab().save(str(snapshot.with_name("detached.png"))), "Detached view capture")
        floating.findChild(QPushButton, "ReturnDetachedTab").click()
        wait_for_jobs(win)
        _check(panes[0].current_tab() is tab and tab.isVisible(), "Return detached tab")
        button = win.workspace_ui.header_buttons[1]
        menu = button.menu()
        menu.aboutToShow.emit()
        next(a for a in menu.actions() if a.text() == "현재 폴더를 납품 패널로 지정").trigger()
        _check("납품" in button.text(), "Missing delivery badge")
        win._set_active_pane(0)
        menu = win.overflow.menu()
        menu.aboutToShow.emit()
        next(a for a in menu.actions() if a.text() == "납품 비교·전송…").trigger()
        wait_for_jobs(win)
        dialog = next(d for d in win.findChildren(Delivery) if d.isVisible())
        _check(len(dialog.rows) == 4 and not dialog.submit.isEnabled(), "Unexpected preview selection")
        dialog.select.click()
        _check(len(dialog.selected()) == 3, "Eligible documents")
        for i, row in enumerate(dialog.rows):
            if row.status == "신규":
                dialog.tree.topLevelItem(i).setCheckState(0, Qt.CheckState.Unchecked)
        if snapshot:
            _check(dialog.grab().save(str(snapshot.with_name("delivery.png"))), "Delivery view capture")

        def answer(yes):
            box = QApplication.activeModalWidget()
            if isinstance(box, QMessageBox):
                if yes:
                    next(b for b in box.buttons() if b.text() == "복사").click()
                else:
                    box.reject()
        for proceed in (False, True):
            QTimer.singleShot(20, lambda ok=proceed: answer(ok))
            dialog.submit.click()
            wait_for_jobs(win)
            if not proceed:
                _check(len(list(dest.iterdir())) == 3, "Cancel wrote files")
        _check("복사 완료 2건" in dialog.status.text(), dialog.status.text())
        _check((dest / "회원가입_v0.10.pptx").read_bytes() == b"new" and
               (dest / "정책정의서 [변경본 001].xlsx").read_bytes() == b"edit" and
               (dest / "정책정의서.xlsx").read_bytes() == b"old" and
               not (dest / "검토의견.hwpx").exists(), "Unexpected delivery result")
        dialog.refresh.click()
        wait_for_jobs(win)
        _check(sum(bool(r.output) for r in dialog.rows) == 1, "Duplicate copy on rescan")
        dialog.reject()
    finally:
        work.data["delivery"] = previous
        work.store.save()
        for pane in panes:
            win.workspace_ui._update_header(pane)
            pane.close_tab(pane.tab_widget.currentIndex())
        wait_for_jobs(win)


def _verify_search(win, root, snapshot):
    import os
    from PyQt6.QtCore import Qt, QItemSelectionModel
    from PyQt6.QtWidgets import QLineEdit, QComboBox, QDialogButtonBox
    from pyquaddir_search import prompt
    folder = root / "검색 자료"
    folder.mkdir()
    for i, name in enumerate(("공통 가이드.pdf", "정책정의서.xlsx", "회원가입_v0.10.pptx", "검토의견.hwpx")):
        sub = folder / ("기획" if i % 2 else "자료")
        sub.mkdir(exist_ok=True)
        item = sub / name
        item.write_bytes(b"a" * (10 ** (i + 1)))
        os.utime(item, (1788000000, 1788000000 - i * 7200))
    pane = win.panes[0]
    win._set_active_pane(0)
    pane.add_new_tab(str(folder))
    wait_for_jobs(win)
    saved = {k: win.config.get(k) for k in ("search_history", "search_options")}
    win.config["search_options"] = {}
    checked = []

    def verify_prompt():
        dialog = QApplication.activeModalWidget()
        try:
            if snapshot:
                _check(dialog.grab().save(str(snapshot.with_name("search-form.png"))), "Search form capture")
            dialog.findChild(QLineEdit, "search_extension").setText("pdf, .PPTX, hwpx, xlsx")
            dialog.findChild(QLineEdit, "search_maximum").setText("1")
            dialog.findChild(QComboBox, "search_maximum_unit").setCurrentText("MB")
            buttons = dialog.findChild(QDialogButtonBox)
            next(b for b in buttons.buttons() if b.text() == "찾기").click()
            checked.append(win.config["search_options"]["maximum"])
        finally:
            if dialog and dialog.isVisible():
                dialog.reject()
    QTimer.singleShot(80, verify_prompt)
    prompt(win, win.file_work.api)
    _check(checked == ["1048576"], "Search size unit conversion")
    page = pane.tab_widget.currentWidget()
    wait_for_jobs(win)
    view = page.view
    model = view.model()
    _check(model.columnCount() == 5 and model.rowCount() == 4, "Search details")
    _check(not view.horizontalHeader().isHidden(), "Missing search headers")
    view.sortByColumn(3, Qt.SortOrder.DescendingOrder)
    _check(model.index(0, 0).data() == "검토의견.hwpx" and model.index(0, 3).data() == "9.8 KB", "Sort by bytes")
    view.selectRow(0)
    view.sortByColumn(1, Qt.SortOrder.DescendingOrder)
    _check(model.index(0, 0).data() == "공통 가이드.pdf" and model.index(0, 2).data() == "PDF 파일", "Sort by time")
    _check(page.selected_file_paths() == [str(folder / "기획" / "검토의견.hwpx")], "Selection after sort")
    flags = QItemSelectionModel.SelectionFlag
    view.selectionModel().select(model.index(0, 4), flags.Select | flags.Rows)
    _check(len(page.selected_file_paths()) == 2, "Duplicate paths across columns")
    if snapshot:
        # Exercise a wide panel without changing the user's layout.
        page.resize(1050, 320)
        page.layout().activate()
        _check(page.grab().save(str(snapshot.with_name("search-details.png"))), "Search view capture")
    def narrow_selection():
        dialog = QApplication.activeModalWidget()
        try:
            dialog.findChild(QComboBox, "search_scope").setCurrentIndex(2)
            buttons = dialog.findChild(QDialogButtonBox)
            next(b for b in buttons.buttons() if b.text() == "찾기").click()
        finally:
            if dialog and dialog.isVisible():
                dialog.reject()
    QTimer.singleShot(60, narrow_selection)
    prompt(win, win.file_work.api)
    wait_for_jobs(win)
    narrowed = pane.tab_widget.currentWidget()
    _check(narrowed is not page and set(narrowed.model.paths) == set(page.selected_file_paths()),
           "Search within selected sorted results")
    pane.close_tab(pane.tab_widget.indexOf(narrowed))
    for key, value in saved.items():
        if value is None:
            win.config.pop(key, None)
        else:
            win.config[key] = value
    view.setCurrentIndex(model.index(0, 4))
    page.reveal(False)
    wait_for_jobs(win)
    _check(pane.current_tab().selected_file_paths() == [str(folder / "자료" / "공통 가이드.pdf")],
           "Opening a sorted result went to a different file")
    pane.close_tab(pane.tab_widget.currentIndex())
    pane.close_tab(pane.tab_widget.indexOf(page))
    pane.close_tab(pane.tab_widget.currentIndex())
    wait_for_jobs(win)


def _verify_quick(win, root, snapshot):
    """Build, search, reopen and remove a disposable folder through the Qt controls."""
    from zipfile import ZipFile
    from PyQt6.QtCore import QEventLoop
    from PyQt6.QtGui import QPainter, QPdfWriter
    from PyQt6.QtWidgets import QCheckBox, QMessageBox, QPushButton
    from pyquaddir_index import projects

    folder = root / "업무 자료"
    folder.mkdir()
    with ZipFile(folder / "회원가입 화면.pptx", "w") as doc:
        doc.writestr("ppt/presentation.xml", "<presentation><sldId/></presentation>")
        doc.writestr("ppt/slides/slide1.xml", "<slide><p><r><t>회원 </t></r><r><t>교육 일정</t></r></p></slide>")
    with ZipFile(folder / "연간 계획.xlsx", "w") as doc:
        doc.writestr("xl/workbook.xml", '<workbook><sheet name="일정"/></workbook>')
        doc.writestr("xl/sharedStrings.xml", "<sst><si><t>신규 교육 일정</t></si></sst>")
        doc.writestr("xl/worksheets/sheet1.xml", '<ws><sheetData><row><c t="s"><v>0</v></c></row></sheetData></ws>')
    with ZipFile(folder / "운영 안내.hwpx", "w") as doc:
        doc.writestr("Contents/section0.xml", "<section><p><run><t>운영자 교육 일정</t></run></p></section>")
    pdf = folder / "참고 자료.pdf"
    writer = QPdfWriter(str(pdf))
    painter = QPainter(writer)
    painter.drawText(500, 500, "December Training")
    painter.end()
    del writer
    pane = win.panes[0]
    win._set_active_pane(0)
    pane.add_new_tab(str(folder))
    wait_for_jobs(win)

    def register():
        dialog = QApplication.activeModalWidget()
        try:
            include = dialog.findChild(QCheckBox, "IndexContent")
            _check(not include.isChecked(), "Content must be opt-in")
            include.setChecked(True)
            if snapshot:
                _check(dialog.grab().save(str(snapshot.with_name("index-register.png"))), "Registration capture")
            dialog.findChild(QPushButton, "Primary").click()
        finally:
            if dialog and dialog.isVisible():
                dialog.reject()

    def settle():
        loop = QEventLoop()
        QTimer.singleShot(135, loop.quit)
        loop.exec()
        wait_for_jobs(win)
    menu = win.overflow.menu()
    menu.aboutToShow.emit()
    next(a for a in menu.actions() if a.text().startswith("빠른 검색")).trigger()
    wait_for_jobs(win)
    page = pane.tab_widget.currentWidget()
    _check(not page.project, "Unexpected project registration")
    QTimer.singleShot(50, register)
    page.refresh.click()
    wait_for_jobs(win)
    _check(page.project and page.project.indexed == 4, page.state.text())
    page.query.setText("입력 중")
    page.query.setText("교육 일정")
    settle()
    _check(len(page.model.paths) == 3, "Missing Office/HWPX text hits")
    if snapshot:
        page.resize(950, 360)
        page.layout().activate()
        _check(page.grab().save(str(snapshot.with_name("quick-search.png"))), "Index view capture")
    pane.close_tab(pane.tab_widget.indexOf(page))
    win.open_quick()
    wait_for_jobs(win)
    page = pane.tab_widget.currentWidget()
    page.query.setText("training")
    settle()
    _check(page.model.paths == [str(pdf)], "Saved index/PDF search")
    pdf.unlink()
    (folder / "추가.txt").write_text("Training session", encoding="utf-8")
    page.refresh.click()
    wait_for_jobs(win)
    settle()
    _check(page.model.paths == [str(folder / "추가.txt")], "Refresh did not replace deleted hits")

    layout = win.current_layout_mode
    win.set_layout_mode("quad")
    other = win.panes[3]
    other.add_new_tab(str(folder))
    win._set_active_pane(3)
    win.open_quick()
    wait_for_jobs(win)
    peer = other.tab_widget.currentWidget()
    peer.query.setText("training")
    settle()
    _check(peer is not page and len(peer.model.paths) == 1, "Second quick search tab")
    peer.view.selectRow(0)
    win._set_active_pane(0)
    win.set_layout_mode("2h")
    _check(not other.isVisible(), "Fourth pane was not hidden")

    def erase():
        box = QApplication.activeModalWidget()
        box.button(QMessageBox.StandardButton.Yes).click()
    QTimer.singleShot(50, erase)
    page.forget()
    wait_for_jobs(win)
    win.set_layout_mode("quad")
    _check(not peer.project and not peer.model.paths and not peer.selected_file_paths(),
           "Removed index still available in a second tab")
    other.close_tab(other.tab_widget.indexOf(peer))
    other.close_tab(other.tab_widget.currentIndex())
    win.set_layout_mode(layout)
    _check(not page.project and not any(p.root == str(folder) for p in projects(page.db))
           and len(list(folder.iterdir())) == 4, "Index removal")
    pane.close_tab(pane.tab_widget.indexOf(page))
    pane.close_tab(pane.tab_widget.currentIndex())
    wait_for_jobs(win)


def verify_menu_actions(win, root, snapshot=None):
    """Return the checks exercised through the toolbar and the panel's real popup."""
    root = Path(root)
    first, other = root / "toolbar", root / "context"
    first.mkdir()
    other.mkdir()
    child = other / "selected-subfolder"
    child.mkdir()
    tabs = [pane.current_tab() for pane in win.panes[:2]]
    tabs[0].navigate_to(str(first))
    tabs[1].navigate_to(str(other))
    wait_for_jobs(win)
    failures = []
    def capture(kind, exception, tb):
        failures.append("".join(traceback.format_exception(kind, exception, tb)))

    old_hook = sys.excepthook
    sys.excepthook = capture
    try:
        created = {}
        for index, (origin, base) in enumerate((("toolbar", first), ("context", other))):
            win._set_active_pane(0)
            if origin == "toolbar":
                menu = win.btn_new.menu()
            else:
                _check(tabs[1].select_specific_file(str(child)), "Could not select the child folder")
                menu = _open_context(tabs[1], snapshot)
                _check(win.active_pane() is win.panes[1], "Right click did not activate its panel")
            actions = _actions(menu)
            _check(len(actions) == len(DEFAULT_NAMES), f"Unexpected number of actions in {origin}")
            names = []
            for action, name in zip(actions, DEFAULT_NAMES):
                _trigger(action, name)
                wait_for_jobs(win)
                target = base / name
                _check(target.is_dir() if name == DEFAULT_NAMES[0]
                       else target.is_file() and target.stat().st_size == 0, f"Creation failed: {name}")
                _check([Path(p) for p in tabs[index].selected_file_paths()] == [target],
                       f"New item was not selected: {name}")
                names.append(name)
            created[origin] = names
        _check(not any(child.iterdir()), "The selected subfolder received files")
        original = other / DEFAULT_NAMES[1]
        original.write_text("preserve", encoding="utf-8")
        after = set(other.iterdir())
        duplicate = original.with_name(original.stem + " (2)" + original.suffix)
        action = _actions(_open_context(tabs[1]))[1]
        _trigger(action, duplicate.name, cancel=True)
        _check(set(other.iterdir()) == after, "Cancel changed the directory")
        _trigger(action, duplicate.name)
        _check(duplicate.is_file() and original.read_text(encoding="utf-8") == "preserve",
               "Collision handling changed existing content")
        _verify_shared(win, root, snapshot)
        _verify_delivery(win, root, snapshot)
        _verify_search(win, root, snapshot)
        _verify_quick(win, root, snapshot)
        _check(not failures, "\n".join(failures))
        return {"created": created, "shared_folders": True, "delivery": True, "detached": True,
                "search_details": True, "quick_search": True, "default_name_selection": True, "new_items_selected": True,
                "inactive_panel": True, "selected_subfolder_preserved": True,
                "cancel_preserved": True, "collision_preserved": True}
    finally:
        sys.excepthook = old_hook
