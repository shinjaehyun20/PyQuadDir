"""Shared controls for the existing Qt views."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPainter, QPixmap, QColor, QShortcut, QKeySequence
from PyQt6.QtWidgets import QMenu, QToolButton, QDialog, QVBoxLayout, QTextBrowser, QPushButton


KEYS = [
    ("Ctrl+1~6", "4분할, 좌우, 상하, 왼쪽 또는 위쪽 중심 3분할, 단일 패널"),
    ("Ctrl+T / Ctrl+W", "탭 열기 / 닫기"),
    ("Ctrl+Shift+K / Ctrl+Shift+L", "탭 복제 / 잠금 전환"),
    ("Alt+← / Alt+→ / Alt+↑ / Backspace", "뒤로 / 앞으로 / 상위 폴더 / 상위 폴더"),
    ("Ctrl+L / F5", "주소 선택 / 새로고침"),
    ("Ctrl+F / F3 / Shift+F3", "찾기 / 다음 결과 / 이전 결과"),
    ("Enter / Ctrl+Enter / Esc", "검색 결과 위치 열기 / 다른 패널에서 열기 / 작업 취소"),
    ("Ctrl+C / Ctrl+X / Ctrl+V", "복사 / 잘라내기 / 붙여넣기"),
    ("Ctrl+Shift+N / Delete", "새 폴더 / 확인 후 영구 삭제"),
    ("F2 / Ctrl+M / Ctrl+Shift+Z", "이름 바꾸기 / 일괄 이름 바꾸기 / 일괄 변경 취소"),
    ("Alt+F5 / Alt+F6", "압축 / 압축 풀기"),
    ("Ctrl+P / Ctrl+B", "빠른 이동 / 하위 파일 모아보기"),
    ("Shift+F2 / Alt+Shift+Enter", "패널 비교 / 폴더 용량"),
    ("Ctrl+Shift+H / Ctrl+Shift+E", "해시와 중복 확인 / 목록 내보내기"),
    ("Ctrl+Shift+S / Ctrl+Shift+D / Ctrl+D", "기준선 저장 / 변경만 보기 / 변경 비교"),
    ("Ctrl+휠 / Shift+F10 / F1", "보기 크기 / 바로 가기 메뉴 / 단축키 일람"),
]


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
    bar = win.cmd_tb
    win.menuBar().hide()
    keep = [win.btn_new, win.act_cut, win.act_copy, win.act_paste, win.act_rename,
            win.btn_view, win.btn_layout_menu]
    for action in bar.actions():
        if bar.widgetForAction(action) not in keep:
            action.setVisible(False)
    win.btn_find = QToolButton()
    win.btn_find.setText("찾기")
    win.btn_find.setToolTip("파일 이름과 내용 찾기 (Ctrl+F)")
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

    def toggle(checked):
        win.config["favorites_visible"] = checked
        win.fav_tb.setVisible(checked)
        win.save_config()

    def fill():
        menu.clear()
        fav = menu.addAction("즐겨찾기 표시")
        fav.setCheckable(True)
        fav.setChecked(win.fav_tb.isVisible())
        fav.triggered.connect(toggle)
        for title, button in [("다른 패널로 전송", win.btn_send), ("압축 및 해제", win.btn_archive),
                              ("정렬", win.btn_sort), ("드라이브", win.btn_drive_menu)]:
            button.menu().setTitle(title)
            menu.addMenu(button.menu())
        for title, button in [("미리보기", win.btn_preview_toggle), ("세부 정보", win.btn_details_toggle),
                              ("테마 전환", win.btn_theme), ("영구 삭제…", win.btn_del)]:
            menu.addAction(title, button.click)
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
    QShortcut(QKeySequence("F1"), win, activated=lambda: help_dialog(win))


def install_columns(table):
    tab = table.dir_tab
    win = tab.main_window
    header = table.horizontalHeader()
    header.setSectionsClickable(True)
    header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
    header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    fields = ("name", "size", "type", "modified")

    def sort(index):
        field = fields[index]
        tab.set_sort(field, not tab.sort_asc if tab.sort_by == field else True)

    def store():
        if not table.isVisible() or getattr(table, "_column_density", "") != "desktop":
            return
        win.config["columns"] = [
            [not table.isColumnHidden(i), header.sectionSize(i) or header.sectionSizeHint(i)]
            for i in (1, 2, 3)]
        win.save_config()

    def context(pos):
        menu = QMenu(header)
        for i in (1, 2, 3):
            action = menu.addAction(table.horizontalHeaderItem(i).text())
            action.setCheckable(True)
            action.setChecked(not table.isColumnHidden(i))
            action.triggered.connect(lambda checked, col=i: (table.setColumnHidden(col, not checked), store()))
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
    header.sectionResized.connect(lambda col, *_: timer.start(250) if col and header.underMouse() else None)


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

