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
        _check(not failures, "\n".join(failures))
        return {"created": created, "shared_folders": True, "default_name_selection": True, "new_items_selected": True,
                "inactive_panel": True, "selected_subfolder_preserved": True,
                "cancel_preserved": True, "collision_preserved": True}
    finally:
        sys.excepthook = old_hook
