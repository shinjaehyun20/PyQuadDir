"""Named Qt workspaces. Folder checks use the shared background coordinator."""
import os
from contextlib import ExitStack

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import QInputDialog, QMenu, QMessageBox

from pyquaddir_workspace_ui import _menu_text, _name


LAYOUTS = {
    "quad": "2×2", "4h": "가로 한 줄", "2h": "좌우", "2v": "상하",
    "3_left": "좌1·우2", "3_top": "상1·하2", "single": "단일",
    "3x2": "6분할(3×2)", "4x2": "8분할(4×2)",
}


def _pages(pane):
    tabs = pane.tab_widget
    return [tabs.widget(i) for i in range(tabs.count())]


def _valid(data, views):
    """Reject a malformed entry before changing any tabs or splitter state."""
    try:
        mode, panes, sizes = data["layout"], data["panes"], data["sizes"]
        if mode not in LAYOUTS or not isinstance(panes, list) or len(panes) not in (4, 6, 8):
            return False
        min_panes = 6 if mode == "3x2" else (8 if mode == "4x2" else 4)
        if len(panes) < min_panes:
            return False
        if type(data["active"]) is not int or not 0 <= data["active"] < len(panes):
            return False
        if not isinstance(sizes, dict):
            return False
        if mode in ("3x2", "4x2") and not ("top" in sizes and "bottom" in sizes):
            return False
        for key, values in sizes.items():
            if key not in ("main", "top", "bottom") or not isinstance(values, list):
                return False
            if key == "main":
                expected = (4,) if mode == "4h" else (2,)
            else:
                expected = (3,) if mode == "3x2" else ((4,) if mode == "4x2" else (2,))
            if len(values) not in expected:
                return False
            if not all(type(n) is int and 0 < n <= 100000 for n in values):
                return False
        if mode == "4h" and "main" not in sizes:
            return False
        for pane in panes:
            tabs, index = pane["tabs"], pane["index"]
            if not isinstance(tabs, list) or type(index) is not int or not 0 <= index < len(tabs):
                return False
            for tab in tabs:
                if tab["view"] not in views or not isinstance(tab["name"], str):
                    return False
                path = tab["path"]
                if not isinstance(path, str) or not os.path.isabs(path) or "\0" in path:
                    return False
    except (TypeError, KeyError):
        return False
    return True


def _inaccessible(paths, stop):
    for path in paths:
        if stop.is_set():
            return
        try:
            with os.scandir(path):
                pass
        except OSError:
            return path


class Presets:
    def __init__(self, window, read_config, views):
        self.win = window
        self.read_config = read_config
        self.views = views
        self.previous = None
        self.menu = QMenu("업무 프리셋", window)
        self.menu.aboutToShow.connect(self.populate)

    def records(self):
        value = self.read_config().get("workspace_presets", {})
        return value if isinstance(value, dict) else {}

    def populate(self):
        menu = self.menu
        menu.clear()
        menu.addAction("현재 작업 저장…", self.save)
        if self.previous is not None:
            menu.addAction("직전 작업으로 돌아가기", lambda: self.load(None))
        records = self.records()
        if not records:
            return
        menu.addSeparator()
        for name, item in records.items():
            label = "확인 필요"
            if _valid(item, self.views):
                count = sum(len(p["tabs"]) for p in item["panes"])
                label = f"{LAYOUTS[item['layout']]} · 탭 {count}개"
            action = menu.addAction(f"{_menu_text(name)}\t{label}")
            action.triggered.connect(lambda checked=False, key=name: self.load(key))
        menu.addSeparator()
        for label, operation in (("이름 바꾸기", self.rename), ("삭제", self.remove)):
            sub = menu.addMenu(label)
            for name in records:
                action = sub.addAction(_menu_text(name))
                action.triggered.connect(lambda checked=False, key=name, op=operation: op(key))

    def capture(self):
        win = self.win
        mode = win.preferred_desktop_layout
        sizes = dict(win.desktop_splits) if isinstance(win.desktop_splits, dict) else {}
        if mode == "4h":
            sizes = {"main": list(win.four_column_widths)}
        if win.viewport_tier == "desktop":
            focus = win.workspace_ui.focus_state
            before_focus = dict(focus[1]) if focus else {}
            for key, splitter in win._splitters():
                values = before_focus.get(splitter, splitter.sizes())
                if len(values) >= 2 and min(values) > 0:
                    sizes[key] = values
        rows = win.workspace_ui.snapshot()["panes"]
        for pane, row in zip(win.panes, rows):
            idx = pane.tab_widget.currentIndex()
            folders = [i for i, tab in enumerate(_pages(pane)) if not hasattr(tab, "cancel_search")]
            row["index"] = max(0, sum(i <= idx for i in folders) - 1)
            for tab, view in zip(row["tabs"], pane.get_all_tab_view_modes()):
                tab["view"] = view
        return {"layout": mode, "sizes": sizes, "active": win.active_pane_index, "panes": rows}

    def _commit(self, records, message):
        self.win.save_config(preset_records=records)
        if self.read_config().get("workspace_presets") != records:
            QMessageBox.warning(self.win, "업무 프리셋", "저장하지 못했습니다. 설정 폴더의 쓰기 권한을 확인하세요.")
            return
        self.win.jobs.cancel(self.win, "preset")
        self.win.show_status_message(message, 4000)

    def _ask(self, title, current=""):
        prompt = "업무 이름 (예: 주간 보고)"
        if not current:
            prompt += "\n패널 배치와 너비, 모든 폴더 탭을 저장합니다."
        value, ok = QInputDialog.getText(self.win, title, prompt, text=current)
        if not ok:
            return
        value = " ".join(value.split())
        if not value or len(value) > 64:
            QMessageBox.warning(self.win, "업무 프리셋", "이름을 1~64자로 입력하세요.")
            return
        return value

    def _confirm(self, text):
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        return QMessageBox.question(self.win, "업무 프리셋", text, yes | no, no) == yes

    def save(self):
        name = self._ask("현재 작업 저장")
        if not name:
            return
        records = self.records()
        key = next((k for k in records if k.casefold() == name.casefold()), None)
        if key and not self._confirm(f"‘{key}’ 프리셋을 현재 작업으로 덮어쓸까요?"):
            return
        item = self.capture()
        if not _valid(item, self.views):
            QMessageBox.warning(self.win, "업무 프리셋", "현재 배치를 저장할 수 없습니다. 폴더 탭을 확인하세요.")
            return
        records[key or name] = item
        self._commit(records, f"‘{key or name}’ 프리셋을 저장했습니다.")

    def rename(self, old):
        name = self._ask("프리셋 이름 바꾸기", old)
        records = self.records()
        if not name or name == old or old not in records:
            return
        if any(k != old and k.casefold() == name.casefold() for k in records):
            QMessageBox.warning(self.win, "업무 프리셋", "이미 사용 중인 이름입니다.")
            return
        records = {name if k == old else k: v for k, v in records.items()}
        self._commit(records, f"프리셋 이름을 ‘{name}’으로 바꿨습니다.")

    def remove(self, name):
        if not self._confirm(f"‘{name}’ 프리셋을 삭제할까요?\n폴더와 파일은 그대로 유지됩니다."):
            return
        records = self.records()
        records.pop(name, None)
        self._commit(records, f"‘{name}’ 프리셋을 삭제했습니다.")

    def load(self, name):
        win = self.win
        win.jobs.cancel(win, "preset")
        item = self.previous if name is None else self.records().get(name)
        if not _valid(item, self.views):
            QMessageBox.warning(win, "업무 프리셋", "저장된 프리셋을 읽을 수 없습니다. 현재 작업을 유지합니다.")
            return
        paths = tuple(dict.fromkeys(tab["path"] for p in item["panes"] for tab in p["tabs"]))
        start = self.capture()

        def checked(missing):
            if missing:
                QMessageBox.warning(win, "업무 프리셋", f"열 수 없는 폴더가 있어 현재 작업을 유지합니다.\n{missing}")
                return
            current = self.capture()
            # Splitter sizes can settle a frame later or change with the window.
            if any(current[k] != start[k] for k in ("layout", "active", "panes")):
                win.show_status_message("확인 중 작업이 바뀌어 프리셋 전환을 중단했습니다.", 5000)
                return
            if self._replace(item):
                self.previous = current
                message = f"‘{name}’ 프리셋을 불러왔습니다." if name is not None else "직전 작업으로 돌아왔습니다."
                win.show_status_message(message, 4000)

        win.show_status_message("프리셋 폴더 확인 중…  Esc로 취소")
        win.jobs.start(win, "preset", lambda stop, emit: _inaccessible(paths, stop), None, checked,
                       lambda reason: QMessageBox.warning(win, "업무 프리셋", f"전환을 완료하지 못했습니다.\n{reason}"))

    def _replace(self, item):
        win, ui = self.win, self.win.workspace_ui
        controller = getattr(win, "_addons_controller", None)
        pages = [tab for pane in win.panes for tab in _pages(pane)]
        if controller and any(controller.tab_locks.is_locked(tab) for tab in pages):
            QMessageBox.warning(win, "업무 프리셋", "잠긴 탭이 있어 전환하지 않았습니다. 잠금을 해제한 뒤 다시 시도하세요.")
            return False
        if any(hasattr(tab, "cancel_search") for tab in pages):
            if not self._confirm("검색 결과 탭을 닫고 전환할까요?\n직전 작업 복원에는 폴더 탭만 포함됩니다."):
                return False
        if win.inspector_pane.isVisible():
            win.close_inspector_pane()
            if win.inspector_pane.isVisible():
                return False
        ui.restore_focus()
        if hasattr(win, "ensure_pane") and len(item["panes"]) > len(win.panes):
            win.ensure_pane(len(item["panes"]) - 1)
        target_panes = list(win.panes[:len(item["panes"])])
        original = [(p, p.tab_widget.count(), p.tab_widget.currentIndex()) for p in target_panes]
        initializing = win._is_initializing
        win._is_initializing = True
        updates = win.updatesEnabled()
        win.setUpdatesEnabled(False)
        try:
            with ExitStack() as stack:
                for pane in target_panes:
                    stack.enter_context(QSignalBlocker(pane.tab_widget))
                # All new tabs must be attached before removing any of the old ones.
                try:
                    for pane, row in zip(target_panes, item["panes"]):
                        for tab in row["tabs"]:
                            pane.add_new_tab(preset_tab=tab)
                except Exception:
                    for pane, count, idx in original:
                        while pane.tab_widget.count() > count:
                            pane.close_tab(pane.tab_widget.count() - 1)
                        pane.tab_widget.setCurrentIndex(idx)
                        pane._refresh_all_tab_titles()
                    raise
                for (pane, count, _), row in zip(original, item["panes"]):
                    for _ in range(count):
                        pane.close_tab(0)
                    pane.tab_widget.setCurrentIndex(row["index"])
                    i = pane.pane_index
                    ui.names[i] = _name(row.get("name"))
                    if row.get("compact") is True:
                        ui.compact.add(i)
                    else:
                        ui.compact.discard(i)
                    ui._update_header(pane)
                    ui._apply_density(pane)
                    pane._on_tab_changed(row["index"])
            mode = item["layout"]
            active = item["active"]
            limit = {"2h": 2, "2v": 2, "3_left": 3, "3_top": 3, "3x2": 6, "4x2": 8}.get(mode, len(item["panes"]))
            if active >= limit:
                active = 0
            win.preferred_desktop_layout = mode
            win.desktop_splits = {} if mode == "4h" else item["sizes"]
            if mode == "4h":
                win.four_column_widths = list(item["sizes"]["main"])
            win._apply_responsive_viewport(win.width(), force=True)
            if hasattr(win, "ensure_pane") and active >= len(win.panes):
                win.ensure_pane(active)
            if hasattr(win, "focus_logical_pane") and mode in ("quad", "4h") and active >= 4:
                win.focus_logical_pane(active)
            else:
                win._set_active_pane(active)
        finally:
            win._is_initializing = initializing
            win.setUpdatesEnabled(updates)
        win.save_config()
        return True
