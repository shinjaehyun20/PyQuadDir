"""Shared controls for the existing Qt views."""
from PyQt6.QtCore import Qt, QTimer, QObject, QEvent
from PyQt6.QtGui import QPainter, QPixmap, QColor, QShortcut, QKeySequence
from PyQt6.QtWidgets import QMenu, QToolButton, QDialog, QVBoxLayout, QTextBrowser, QPushButton


KEYS = [
    ("Ctrl+1~6", "4분할, 좌우, 상하, 왼쪽 또는 위쪽 중심 3분할, 단일 패널"),
    ("Ctrl+T / Ctrl+W", "탭 열기 / 닫기"),
    ("Ctrl+Shift+K / Ctrl+Shift+L", "탭 복제 / 잠금 전환"),
    ("Alt+← / Alt+→ / Alt+↑ / Backspace", "뒤로 / 앞으로 / 상위 폴더 / 상위 폴더"),
    ("Ctrl+L / F5", "주소 선택 / 새로고침"),
    ("Ctrl+H", "문서·선택 파일·폴더에서 내용 찾기 및 바꾸기"),
    ("Ctrl+Shift+F", "등록한 폴더에서 파일 이름·문서 본문 빠른 검색"),
    ("Ctrl+F / F3 / Shift+F3", "찾기 / 다음 결과 / 이전 결과"),
    ("Enter / Ctrl+Enter / Esc", "검색 결과 위치 열기 / 다른 패널에서 열기 / 작업 취소"),
    ("Ctrl+C / Ctrl+X / Ctrl+V", "복사 / 잘라내기 / 붙여넣기"),
    ("Ctrl+Shift+N / Delete", "새 폴더 / PyQuadDir 휴지통으로 이동"),
    ("Shift+Delete", "확인 후 영구 삭제"),
    ("Space", "파일 목록에서 미리보기 열기·닫기"),
    ("F2 / Ctrl+M / Ctrl+Shift+Z", "이름 바꾸기 / 일괄 이름 바꾸기 / 일괄 변경 취소"),
    ("Alt+F5 / Alt+F6", "압축 / 압축 풀기"),
    ("Ctrl+P / Ctrl+B", "빠른 이동 / 하위 파일 모아보기"),
    ("Shift+F2 / Alt+Shift+Enter", "패널 비교 / 폴더 용량"),
    ("Ctrl+Shift+H / Ctrl+Shift+E", "해시와 중복 확인 / 목록 내보내기"),
    ("Ctrl+Shift+S / Ctrl+Shift+D / Ctrl+D", "기준선 저장 / 변경만 보기 / 변경 비교"),
    ("Ctrl+휠 / Shift+F10 / F1", "보기 크기 / 바로 가기 메뉴 / 단축키 일람"),
]


def paint_command(p, kind, size, ink, accent, warm):
    """Draw toolbar and menu glyphs on the existing 20-unit grid."""
    from PyQt6.QtCore import QPointF, QRectF
    from PyQt6.QtGui import QPainterPath, QPen
    from math import sin, cos, pi

    p.scale(size / 20, size / 20)
    def stroke(color, width=1.6):
        p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
    def line(x, y, X, Y):
        p.drawLine(QPointF(x, y), QPointF(X, Y))
    def box(x, y, w, h):
        p.drawRoundedRect(QRectF(x, y, w, h), 1.4, 1.4)

    stroke(ink)
    if kind == "cut":
        line(7, 13, 17, 3)
        line(7, 7, 17, 17)
        stroke(accent, 1.8)
        for y in (2.8, 11.8):
            p.drawEllipse(QRectF(2, y, 5.4, 5.4))
    elif kind == "copy":
        p.drawPath(_polyline([(5, 13), (2, 13), (2, 2), (12, 2), (12, 5)]))
        stroke(accent)
        box(6, 6, 11, 12)
    elif kind == "paste":
        p.drawPath(_polyline([(6, 4), (3, 4), (3, 18), (17, 18), (17, 4), (14, 4)]))
        stroke(accent)
        box(6.5, 2, 7, 4)
        line(7, 10, 13, 10)
        line(7, 13.5, 11, 13.5)
    elif kind == "rename":
        line(10, 17, 18, 17)
        stroke(accent)
        p.drawPath(_polyline([(2, 17.5), (3, 13), (14, 2), (17.5, 5.5), (6.5, 16.5), (2, 17.5)]))
        line(11.5, 4.5, 15, 8)
    elif kind == "filter":
        stroke(accent, 1.8)
        p.drawPath(_polyline([(2, 3), (18, 3), (12, 10), (12, 15), (8, 17), (8, 10), (2, 3)]))
    elif kind == "favorite":
        stroke(warm, 1.6)
        points = []
        for i in range(10):
            radius = 8.4 if i % 2 == 0 else 4.1
            angle = i * pi / 5 - pi / 2
            points.append((10 + radius * cos(angle), 10 + radius * sin(angle)))
        p.drawPath(_polyline(points + [points[0]]))
    elif kind == "path":
        p.translate(10, 10)
        p.rotate(-45)
        box(-10, -3.5, 8, 7)
        box(2, -3.5, 8, 7)
        stroke(accent, 2)
        line(-5, 0, 5, 0)
    elif kind == "view":
        for y in (4, 10, 16):
            stroke(accent, 2.6)
            line(2.7, y, 3.4, y)
            stroke(ink, 1.7)
            line(7.5, y, 17.5, y)
    elif kind == "light":
        stroke(warm)
        p.drawEllipse(QRectF(6, 6, 8, 8))
        for i in range(8):
            x, y = cos(i*pi/4), sin(i*pi/4)
            line(10+6.5*x, 10+6.5*y, 10+8.5*x, 10+8.5*y)
    elif kind == "dark":
        stroke(accent)
        moon = QPainterPath(QPointF(10, 2))
        moon.cubicTo(0, 2, 0, 18, 10, 18)
        moon.quadTo(16, 18, 18, 12)
        moon.cubicTo(11, 14, 7, 8, 10, 2)
        p.drawPath(moon)


def _polyline(points):
    from PyQt6.QtGui import QPainterPath
    path = QPainterPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    return path


def theme_choices(menu, win, icon):
    from PyQt6.QtGui import QActionGroup
    if not hasattr(menu, "theme_group"):
        menu.theme_group = QActionGroup(menu)
        menu.theme_group.setExclusive(True)
    group = menu.theme_group
    for dark, label in ((False, "라이트 모드"), (True, "다크 모드")):
        a = menu.addAction(label + ("\t현재" if win.dark_mode == dark else ""))
        group.addAction(a)
        a.setCheckable(True)
        a.setChecked(win.dark_mode == dark)
        a.setIcon(icon("dark" if dark else "light", win.dark_mode))
        a.triggered.connect(lambda checked, value=dark: win._toggle_theme() if value != win.dark_mode else None)
    menu.addSeparator()


def help_dialog(win):
    dialog = QDialog(win)
    dialog.setWindowTitle("단축키 일람")
    layout = QVBoxLayout(dialog)
    text = QTextBrowser()
    text.setHtml("<table cellspacing='8'>" + "".join(
        f"<tr><td><b>{key}</b></td><td>{effect}</td></tr>" for key, effect in KEYS) + "</table>")
    layout.addWidget(text)
    close = QPushButton("닫기")
    close.clicked.connect(dialog.accept)
    layout.addWidget(close)
    dialog.resize(min(720, win.width()), min(640, win.height()))
    dialog.exec()


def install(win, icon):
    from pyquaddir_shared import show_shared
    win.open_shared = lambda new_tab=False: show_shared(win, new_tab)
    from pyquaddir_index_ui import open_quick
    win.open_quick = lambda: open_quick(win)
    win.quick_shortcut = QShortcut(QKeySequence("Ctrl+Shift+F"), win, activated=win.open_quick)
    win.command_icon = icon
    bar = win.cmd_tb
    win.menuBar().hide()
    keep = [win.btn_new, win.act_cut, win.act_copy, win.act_paste, win.act_rename,
            win.btn_view, win.btn_layout_menu, win.btn_theme]
    for action in bar.actions():
        if bar.widgetForAction(action) not in keep:
            action.setVisible(False)
    win.btn_theme.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    class StashToolbarButton(QToolButton):
        def __init__(self, host_win):
            super().__init__(host_win)
            self.host_win = host_win
            self.setText("임시 보관함")
            self.setObjectName("StashToolbarBtn")
            self.setAcceptDrops(True)
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.setToolTip("임시 보관함 열기 · 파일을 여기로 끌어 놓으면 기존 파일 위치는 유지한 채 담아둡니다")
            self.clicked.connect(lambda: host_win.file_work.open(0) if hasattr(host_win, "file_work") else None)

        def dragEnterEvent(self, event):
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
            else:
                event.ignore()

        def dropEvent(self, event):
            urls = event.mimeData().urls()
            paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
            if paths and hasattr(self.host_win, "file_work"):
                self.host_win.file_work.add(paths)
                event.acceptProposedAction()
            else:
                event.ignore()

    win.btn_stash = StashToolbarButton(win)
    win.btn_stash.setIcon(icon("copy", win.dark_mode))
    bar.addWidget(win.btn_stash)

    win.btn_find = QToolButton()
    win.btn_find.setText("파일 찾기")
    win.btn_find.setToolTip("하위 폴더까지 이름과 내용으로 검색 (Ctrl+F)")
    win.btn_find.setIcon(icon("search", win.dark_mode))
    win.btn_find.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    win.btn_find.clicked.connect(win.open_search)
    bar.insertWidget(bar.actions()[0], win.btn_find)
    win.overflow = QToolButton()
    win.overflow.setText("더 보기 ▼")
    win.overflow.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu = QMenu(win.overflow)
    win.overflow.setMenu(menu)
    bar.insertWidget(bar.actions()[1], win.overflow)

    def toggle_fav(checked=None):
        target = (not bool(getattr(win, "favorites_visible", True))) if checked is None else bool(checked)
        win.favorites_visible = target
        win.config["favorites_visible"] = target
        win.fav_tb.setVisible(target)
        win.save_config()

    win.toggle_favorites_bar = toggle_fav

    def fill():
        menu.clear()
        if not win.btn_view.isVisible():
            win.view_menu.setTitle("보기")
            win.view_menu.setEnabled(True)
            menu.addMenu(win.view_menu)
        if not win.btn_layout_menu.isVisible():
            win.layout_menu.setTitle("레이아웃")
            win.layout_menu.setEnabled(True)
            menu.addMenu(win.layout_menu)
        menu.addAction("빠른 검색…\tCtrl+Shift+F", win.open_quick)
        menu.addAction("Google Drive 공유 문서함", win.open_shared)
        fav = menu.addAction("즐겨찾기 바 표시\tCtrl+Shift+B")
        fav.setCheckable(True)
        fav.setChecked(bool(getattr(win, "favorites_visible", True)))
        fav.triggered.connect(toggle_fav)
        for title, button in [("다른 패널로 전송", win.btn_send), ("압축 및 해제", win.btn_archive),
                              ("정렬", win.btn_sort), ("드라이브", win.btn_drive_menu)]:
            sub_menu = button.menu()
            sub_menu.setTitle(title)
            sub_menu.setEnabled(True)
            menu.addMenu(sub_menu)
        # Hidden toolbar widgets are disabled by Qt; always invoke slots directly.
        is_preview = win.inspector_pane.isVisible() and win.inspector_pane.mode == "preview"
        is_details = win.inspector_pane.isVisible() and win.inspector_pane.mode == "details"
        act_preview = menu.addAction(win.btn_preview_toggle.icon(), "미리보기",
                                     lambda: win.toggle_inspector_pane("preview", not is_preview))
        act_preview.setCheckable(True)
        act_preview.setChecked(is_preview)
        act_details = menu.addAction(win.btn_details_toggle.icon(), "세부 정보",
                                     lambda: win.toggle_inspector_pane("details", not is_details))
        act_details.setCheckable(True)
        act_details.setChecked(is_details)
        menu.addAction(win.btn_theme.icon(),
                       "라이트 모드로 전환" if win.dark_mode else "다크 모드로 전환",
                       win._toggle_theme)
        menu.addAction(win.btn_del.icon(), "휴지통으로 이동…", win._shortcut_delete)
        if hasattr(win, "file_work"):
            win.file_work.menu(menu)
        if hasattr(win, "tools_access_menu"):
            menu.addMenu(win.tools_access_menu)
        menu.addAction("단축키 일람 (F1)", lambda: help_dialog(win))
        menu.addAction("버전정보", win.show_version_info)

    menu.aboutToShow.connect(fill)

    def address():
        pane = win.active_pane()
        tab = pane.current_tab()
        if not tab:
            tab = pane.add_new_tab(pane.tab_widget.currentWidget().current_path)
        tab.address_edit.setFocus()
        tab.address_edit.selectAll()

    QShortcut(QKeySequence("Ctrl+L"), win, activated=address)
    QShortcut(QKeySequence("Ctrl+Shift+B"), win, activated=lambda: toggle_fav(None))
    QShortcut(QKeySequence("F1"), win, activated=lambda: help_dialog(win))


def _sync_columns_all_tables(win, source_table=None):
    columns = win.config.get("columns", [])
    has_cols = isinstance(columns, list) and len(columns) == 3
    for pane in getattr(win, "panes", ()):
        tw = getattr(pane, "tab_widget", None)
        if tw is None:
            continue
        for idx in range(tw.count()):
            tab = tw.widget(idx)
            t = getattr(tab, "table", None)
            if t is None or t is source_table:
                continue
            if has_cols and getattr(t, "_column_density", "") == "desktop":
                for i, value in enumerate(columns, 1):
                    if isinstance(value, list) and len(value) == 2 and isinstance(value[1], int):
                        t.setColumnWidth(i, max(45, min(value[1], 800)))
                        t.setColumnHidden(i, not value[0])
            if hasattr(t, "_apply_name_column_width"):
                t._apply_name_column_width(force=True)


def reset_column_widths(table):
    win = table.dir_tab.main_window
    win.config["name_column_width"] = None
    win.config["columns"] = []
    tier = getattr(win, "viewport_tier", "desktop")
    for pane in getattr(win, "panes", ()):
        tw = getattr(pane, "tab_widget", None)
        if tw is None:
            continue
        for idx in range(tw.count()):
            tab = tw.widget(idx)
            t = getattr(tab, "table", None)
            if t is None:
                continue
            t._column_density = None
            if hasattr(t, "apply_responsive_columns"):
                t.apply_responsive_columns(tier)
            elif hasattr(t, "_apply_name_column_width"):
                t._apply_name_column_width()
    win.save_config()


def install_columns(table):
    tab = table.dir_tab
    win = tab.main_window
    header = table.horizontalHeader()
    header.setSectionsClickable(True)
    header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
    header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    fields = ("name", "size", "type", "modified")
    state = {"press_widths": None}

    def sort(index):
        field = fields[index]
        tab.set_sort(field, not tab.sort_asc if tab.sort_by == field else True)

    def store(force_visibility=False):
        prev = state["press_widths"]
        state["press_widths"] = None
        table._user_resizing_columns = False
        if not table.isVisible():
            return
        current = [header.sectionSize(i) or header.sectionSizeHint(i) for i in (0, 1, 2, 3)]
        changed = False
        if prev is not None and current[0] != prev[0]:
            win.config["name_column_width"] = max(120, min(int(current[0]), 1200))
            changed = True
        density = getattr(table, "_column_density", "")
        if density == "desktop" and (force_visibility or (prev is not None and any(current[i] != prev[i] for i in (1, 2, 3)))):
            win.config["columns"] = [
                [not table.isColumnHidden(i), max(45, min(int(current[i]), 800))]
                for i in (1, 2, 3)
            ]
            changed = True
        if force_visibility and density != "desktop":
            changed = True
        saved_name = win.config.get("name_column_width")
        if not (isinstance(saved_name, int) and not isinstance(saved_name, bool)) and hasattr(table, "_apply_name_column_width"):
            table._apply_name_column_width(force=True)
        if changed or force_visibility:
            win.save_config()
            _sync_columns_all_tables(win, source_table=table)

    def fit_name():
        table.resizeColumnToContents(0)
        fitted = max(120, min(int(header.sectionSize(0) or table.columnWidth(0)), 1200))
        table.setColumnWidth(0, fitted)
        win.config["name_column_width"] = fitted
        win.save_config()
        _sync_columns_all_tables(win, source_table=table)

    def context(pos):
        menu = QMenu(header)
        for i in (1, 2, 3):
            action = menu.addAction(table.horizontalHeaderItem(i).text())
            action.setCheckable(True)
            action.setChecked(not table.isColumnHidden(i))
            action.triggered.connect(lambda checked, col=i: (table.setColumnHidden(col, not checked), store(force_visibility=True)))
        menu.addSeparator()
        fit_action = menu.addAction("이름 열 내용에 맞추기")
        fit_action.triggered.connect(fit_name)
        reset_action = menu.addAction("컬럼 너비 자동 맞춤(초기화)")
        reset_action.triggered.connect(lambda: reset_column_widths(table))
        menu.addSeparator()
        action = menu.addAction("폴더 먼저")
        action.setCheckable(True)
        action.setChecked(win.config.get("folders_first", True))
        def folders(checked):
            win.config["folders_first"] = checked
            win.refresh_all_panes()
            win.save_config()
        action.triggered.connect(folders)
        menu.exec(header.mapToGlobal(pos))

    header.customContextMenuRequested.connect(context)
    header.sectionClicked.connect(sort)
    timer = QTimer(table)
    timer.setSingleShot(True)
    timer.timeout.connect(store)
    # Reparenting splitters also resizes columns. Only persist user adjustments.
    class HeaderRelease(QObject):
        def eventFilter(self, obj, event):
            et = event.type()
            if et in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick) and event.button() == Qt.MouseButton.LeftButton:
                table._user_resizing_columns = True
                state["press_widths"] = [header.sectionSize(i) for i in (0, 1, 2, 3)]
                if et == QEvent.Type.MouseButtonDblClick:
                    timer.start(250)
            elif et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                timer.start(250)
            return False
    header.column_release = HeaderRelease(header)
    header.viewport().installEventFilter(header.column_release)


def badge(drag, count):
    image = QPixmap(78, 28)
    image.fill(QColor("#1D4ED8"))
    painter = QPainter(image)
    painter.setPen(QColor("white"))
    painter.drawText(image.rect(), Qt.AlignmentFlag.AlignCenter, f"{count:,}개")
    painter.end()
    drag.setPixmap(image)
    drag.setHotSpot(image.rect().center())


def highlight(view, active):
    pane = view.dir_tab.pane
    pane.setStyleSheet("QFrame#ExplorerPane { border: 2px solid #38BDF8; }" if active else "")
