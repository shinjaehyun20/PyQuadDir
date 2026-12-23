"""Qt explorer workspace names, tab density and temporary pane focus."""

from collections import defaultdict, deque
import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QInputDialog, QLineEdit, QMainWindow, QMenu, QToolButton


def _name(value):
    return " ".join(value.split())[:64] if isinstance(value, str) else ""


def _path_key(value):
    return os.path.normcase(os.path.normpath(value)) if isinstance(value, str) and value else ""


def _menu_text(value):
    return value.replace("&", "&&")


class WorkspaceUI:
    def __init__(self, window):
        self.window = window
        self.names = {}
        self.compact = set()
        self.header_buttons = {}
        self.restore_buttons = {}
        self.focus_state = None

    def install(self):
        config = self.window.config.get("workspace_ui")
        rows = config.get("panes") if isinstance(config, dict) else None
        for i, pane in enumerate(self.window.panes):
            row = rows[i] if isinstance(rows, list) and i < len(rows) else None
            if not isinstance(row, dict) and i >= 4:
                specs = getattr(self.window, "_extra_pane_specs", ())
                if 0 <= i - 4 < len(specs):
                    spec = specs[i - 4]
                    row = {
                        "name": spec.get("name", ""),
                        "compact": spec.get("compact", False),
                        "tabs": spec.get("tab_names", []),
                    }
            if isinstance(row, dict):
                self.names[i] = _name(row.get("name"))
                if row.get("compact") is True:
                    self.compact.add(i)
                self._restore_tabs(pane, row.get("tabs"))
            self._install_header(pane)
            # Scroll on overflow instead of eliding the already measured label again.
            pane.tab_widget.setElideMode(Qt.TextElideMode.ElideNone)
            self._apply_density(pane)
            pane._refresh_all_tab_titles()
            # QTabWidget updates its stacked page order before emitting tabMoved.
            pane.tab_widget.tabBar().tabMoved.connect(lambda *_: self.window.save_config())

    @staticmethod
    def _restore_tabs(pane, rows):
        if not isinstance(rows, list):
            return
        by_path = defaultdict(deque)
        for row in rows:
            if isinstance(row, dict) and _path_key(row.get("path")):
                by_path[_path_key(row["path"])].append(_name(row.get("name")))
        for i in range(pane.tab_widget.count()):
            tab = pane.tab_widget.widget(i)
            names = by_path.get(_path_key(tab.current_path))
            if names:
                tab.setProperty("workspaceName", names.popleft())

    def register_pane(self, pane, spec=None):
        """지연 생성된 패널(#5~#8)에 별칭·밀도·탭 별칭·헤더 드롭다운을 연결한다."""
        i = pane.pane_index
        is_new = i not in self.header_buttons
        if isinstance(spec, dict):
            self.names[i] = _name(spec.get("name"))
            if spec.get("compact") is True:
                self.compact.add(i)
            else:
                self.compact.discard(i)
            self._restore_tabs(pane, spec.get("tab_names"))
        if is_new:
            self._install_header(pane)
            pane.tab_widget.tabBar().tabMoved.connect(lambda *_: self.window.save_config())
        pane.tab_widget.setElideMode(Qt.TextElideMode.ElideNone)
        self._apply_density(pane)
        pane._refresh_all_tab_titles()

    def snapshot(self):
        panes = []
        for pane in self.window.panes:
            tabs = [pane.tab_widget.widget(i) for i in range(pane.tab_widget.count())]
            panes.append({
                "name": self.pane_alias(pane.pane_index),
                "compact": pane.pane_index in self.compact,
                "tabs": [{"path": tab.current_path, "name": self._tab_alias(tab)} for tab in tabs if not hasattr(tab, "cancel_search")],
            })
        return {"panes": panes}

    def pane_alias(self, index):
        return self.names.get(index, "")

    def _display_pane_label(self, index):
        alias = self.pane_alias(index)
        if not alias and index >= 4:
            specs = getattr(self.window, "_extra_pane_specs", ())
            if 0 <= index - 4 < len(specs):
                alias = _name(specs[index - 4].get("name", ""))
        work = getattr(self.window, "file_work", None)
        delivery = work.data.get("delivery", {}) if work else {}
        pin_mark = " ★납품" if delivery.get("panel") == index else ""
        if index < len(self.window.panes):
            tab_cnt = self.window.panes[index].tab_widget.count()
        else:
            specs = getattr(self.window, "_extra_pane_specs", ())
            tab_cnt = len(specs[index - 4].get("tabs", ())) if 0 <= index - 4 < len(specs) else 0
        title = alias or f"패널 {index + 1}"
        return f"#{index + 1} {_menu_text(title)} (탭 {tab_cnt}){pin_mark}"

    @staticmethod
    def _tab_alias(tab):
        return _name(tab.property("workspaceName"))

    def tab_text(self, pane, tab, fallback):
        name = self._tab_alias(tab)
        text = name or fallback
        metrics = pane.tab_widget.tabBar().fontMetrics()
        compact = pane.pane_index in self.compact
        limit = metrics.horizontalAdvance("가" * (12 if compact else 16))
        return _menu_text(metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, limit))

    def tab_tooltip(self, tab, path):
        alias = self._tab_alias(tab)
        return f"{alias}\n전체 경로: {path}" if alias else f"전체 경로: {path}"

    def _install_header(self, pane):
        header = pane.layout().itemAt(0).layout()
        button = QToolButton(pane)
        button.setObjectName("WorkspacePaneMenu")
        button.setStyleSheet(
            "QToolButton#WorkspacePaneMenu { background: #2563eb; color: white; "
            "border: 1px solid #60a5fa; border-radius: 5px; min-height: 28px; "
            "padding: 4px 10px; font-size: 12.5px; font-weight: 600; }"
            "QToolButton#WorkspacePaneMenu:hover, QToolButton#WorkspacePaneMenu:focus { background: #1d4ed8; }"
            "QToolButton#WorkspacePaneMenu::menu-indicator { image: none; width: 0px; }"
        )
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(button)
        button.workspace_menu = menu
        button.setMenu(menu)
        menu.aboutToShow.connect(lambda: self._fill_header_menu(menu, pane))
        header.replaceWidget(pane.badge_label, button)
        pane.badge_label.hide()
        self.header_buttons[pane.pane_index] = button

        restore = QToolButton(pane)
        restore.setText("분할 복원")
        restore.setToolTip("집중 보기 전의 패널과 분할 비율로 돌아가기")
        restore.clicked.connect(self.restore_focus)
        header.insertWidget(header.indexOf(pane.btn_new_tab), restore)
        restore.hide()
        self.restore_buttons[pane.pane_index] = restore
        self._update_header(pane)
        header.removeWidget(button)
        pane.path_title_label.hide()
        pane.layout().takeAt(0)
        header.setParent(None)
        from PyQt6.QtWidgets import QWidget
        corner = QWidget(pane.tab_widget)
        header.setContentsMargins(0, 1, 2, 1)
        corner.setLayout(header)
        pane.tab_widget.setCornerWidget(button, Qt.Corner.TopLeftCorner)
        pane.tab_widget.setCornerWidget(corner, Qt.Corner.TopRightCorner)
        pane.layout().setContentsMargins(3, 3, 3, 2)

    def _update_header(self, pane):
        i = pane.pane_index
        alias = self.pane_alias(i)
        pane.pane_title = alias or f"패널 {i + 1}"
        button = self.header_buttons[i]
        title = alias or f"#{i + 1}"
        work = getattr(self.window, "file_work", None)
        delivery = work.data.get("delivery", {}) if work else {}
        pinned = delivery.get("panel") == i
        if pinned:
            title = "납품 · " + title
        display = button.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, 110)
        button.setText(_menu_text(display) + " ▼")
        button.setAccessibleName(f"{pane.pane_title} 메뉴")
        button.setToolTip(f"{pane.pane_title} (#{i + 1})\n패널·탭 이름, 탭 목록, 집중 보기")

        if pinned:
            button.setToolTip(button.toolTip() + "\n납품 폴더 · " + str(delivery.get("path", "")))

    def _fill_header_menu(self, menu, pane):
        menu.clear()
        if self.window.viewport_tier != "desktop":
            if self.window.viewport_tier == "mobile_landscape":
                for i, label in enumerate(("#1 · #2 함께 보기", "#3 · #4 함께 보기")):
                    action = menu.addAction(label)
                    action.triggered.connect(lambda checked=False, pair=i: self.window._switch_landscape_pane_pair(pair))
            max_count = min(len(self.window.panes), getattr(self.window, "MAX_PANES", 4))
            for i in range(max_count):
                title = self.pane_alias(i) or "패널"
                action = menu.addAction(f"#{i + 1} {_menu_text(title)}만 보기")
                action.triggered.connect(lambda checked=False, index=i: self.window._switch_mobile_single_pane(index))
            menu.addSeparator()
        if hasattr(self.window, "file_work"):
            self.window.file_work.delivery_menu(menu, pane)
            menu.addSeparator()
        menu.addAction("패널 이름 바꾸기…", lambda: self._rename(pane))
        tab = pane.current_tab()
        if tab is not None:
            menu.addAction("현재 탭 이름 바꾸기…", lambda: self._rename(pane, tab))
        menu.addSeparator()
        tabs = pane.tab_widget
        tab_menu = menu.addMenu(f"열린 탭 ({tabs.count()})")
        tab_menu.setToolTipsVisible(True)
        pages = [tabs.widget(i) for i in range(tabs.count())]
        paths = [p.current_path for p in pages]
        labels = [self._tab_alias(p) or pane._short_tab_name(p.current_path, paths) for p in pages]
        locations = defaultdict(set)
        for label, path in zip(labels, paths):
            locations[label.casefold()].add(_path_key(path))
        for i in range(tabs.count()):
            page, name = pages[i], labels[i]
            if len(locations[name.casefold()]) > 1:
                parts = os.path.normpath(page.current_path).split(os.sep)
                other_paths = locations[name.casefold()] - {_path_key(page.current_path)}
                for depth in range(1, len(parts) + 1):
                    suffix = os.sep.join(parts[-depth:])
                    if not any(p == _path_key(suffix) or p.endswith(os.sep + _path_key(suffix)) for p in other_paths):
                        break
                from pyquaddir_shared import display_path
                friendly = display_path(page.current_path)
                name = f"{name} · {friendly if friendly != page.current_path else suffix}"
            action = tab_menu.addAction(f"{i + 1}. {_menu_text(name)}")
            action.setCheckable(True)
            action.setChecked(page is tab)
            action.setToolTip(page.current_path)
            action.triggered.connect(lambda checked=False, p=page: self._select_tab(pane, p))
        if hasattr(self.window, "swap_pane_into_slot") and getattr(self.window, "MAX_PANES", 4) > 4:
            swap_menu = menu.addMenu("이 자리에 다른 패널 보기 (스왑)")
            visible_slots = list(getattr(self.window, "slot_map", [0, 1, 2, 3]))
            cur_mode = getattr(self.window, "current_layout_mode", "quad")
            if cur_mode in ("quad", "4h"):
                on_screen = [idx for idx in visible_slots if idx != pane.pane_index]
                bg_list = [idx for idx in range(self.window.MAX_PANES) if idx not in visible_slots]
                if on_screen:
                    swap_menu.addSection("현재 화면 패널 (위치 맞교환)")
                    for idx in on_screen:
                        alias = self._display_pane_label(idx)
                        act = swap_menu.addAction(alias)
                        act.triggered.connect(
                            lambda checked=False, c=pane.pane_index, t=idx: self.window.swap_pane_into_slot(c, t)
                        )
                if bg_list:
                    swap_menu.addSeparator()
                    swap_menu.addSection("백그라운드 패널 (이 자리로 호출)")
                    for idx in bg_list:
                        alias = self._display_pane_label(idx)
                        act = swap_menu.addAction(alias)
                        act.triggered.connect(
                            lambda checked=False, c=pane.pane_index, t=idx: self.window.swap_pane_into_slot(c, t)
                        )
                if visible_slots not in ([0, 1, 2, 3], [4, 5, 6, 7]):
                    swap_menu.addSeparator()
                    act_reset = swap_menu.addAction("기본 보드 배치(#1~#4)로 정렬")
                    act_reset.triggered.connect(lambda: self.window.set_board(0))
            else:
                for idx in range(self.window.MAX_PANES):
                    if idx == pane.pane_index:
                        continue
                    alias = self._display_pane_label(idx)
                    act = swap_menu.addAction(alias)
                    act.triggered.connect(
                        lambda checked=False, t=idx: self.window.focus_logical_pane(t)
                    )
        self._add_density_action(menu, pane)
        focused = self.focus_state is not None
        action = menu.addAction("원래 분할로 복원" if focused else "이 패널만 보기")
        action.setEnabled(focused or sum(not p.isHidden() for p in self.window.panes) > 1)
        action.triggered.connect(lambda: self.restore_focus() if focused else self._focus(pane))

    def add_tab_actions(self, menu, pane, tab):
        """Append commands for the right-clicked tab, even if it is inactive."""
        menu.addSeparator()
        menu.addAction("이 탭 이름 바꾸기…", lambda: self._rename(pane, tab))
        if hasattr(self.window, "file_work") and hasattr(tab, "stack"):
            work = self.window.file_work
            work.command(menu, "새 창으로 분리", lambda: work.detach(pane, tab))
        self._add_density_action(menu, pane)

    def _select_tab(self, pane, tab):
        self.window._set_active_pane(pane.pane_index)
        pane.tab_widget.setCurrentWidget(tab)

    def _rename(self, pane, tab=None):
        current = self.pane_alias(pane.pane_index) if tab is None else self._tab_alias(tab)
        subject = "패널" if tab is None else "탭"
        dialog = QInputDialog(pane)
        dialog.setWindowTitle(f"{subject} 이름 바꾸기")
        dialog.setLabelText("표시 이름 (비워 두면 기본 이름으로 복원)")
        dialog.setTextValue(current)
        dialog.findChild(QLineEdit).setMaxLength(64)
        if not dialog.exec():
            return
        name = _name(dialog.textValue())
        if tab is None:
            self.names[pane.pane_index] = name
            self._update_header(pane)
            if pane.current_tab() is not None:
                pane.current_tab().update_status_summary()
        else:
            tab.setProperty("workspaceName", name)
            pane._refresh_all_tab_titles()
        self.window.save_config()

    def _add_density_action(self, menu, pane):
        action = menu.addAction("탭 작게 표시")
        action.setCheckable(True)
        action.setChecked(pane.pane_index in self.compact)
        action.triggered.connect(lambda checked: self._set_density(pane, checked))

    def _set_density(self, pane, compact):
        if compact:
            self.compact.add(pane.pane_index)
        else:
            self.compact.discard(pane.pane_index)
        self._apply_density(pane)
        pane._refresh_all_tab_titles()
        self.window.save_config()

    def _apply_density(self, pane):
        bar = pane.tab_widget.tabBar()
        if pane.pane_index in self.compact:
            bar.setStyleSheet("QTabBar::tab { min-height: 24px; padding: 3px 6px; margin-right: 1px; }")
        else:
            bar.setStyleSheet("")

    def _focus(self, pane):
        if self.focus_state is not None:
            return
        window = self.window
        splitters = (window.main_splitter, window.top_splitter, window.bottom_splitter)
        widgets = [*window.panes, window.top_splitter, window.bottom_splitter]
        self.focus_state = (
            [(widget, not widget.isHidden()) for widget in widgets],
            [(splitter, splitter.sizes()) for splitter in splitters],
        )
        window._set_active_pane(pane.pane_index)
        for other in window.panes:
            if other is not pane:
                other.hide()
        for group in (window.top_splitter, window.bottom_splitter):
            if group.parentWidget() is window.main_splitter and not group.isAncestorOf(pane):
                group.hide()
        self.restore_buttons[pane.pane_index].show()

    def restore_focus(self):
        if self.focus_state is None:
            return
        visibility, sizes = self.focus_state
        self.focus_state = None
        for button in self.restore_buttons.values():
            button.hide()
        for widget, visible in visibility:
            widget.setVisible(visible)
        for splitter, values in sizes:
            if values and len(values) == splitter.count():
                splitter.setSizes(values)


def install_workspace_ui(window):
    if not isinstance(window, QMainWindow):
        return None
    controller = WorkspaceUI(window)
    window.workspace_ui = controller
    controller.install()
    return controller
