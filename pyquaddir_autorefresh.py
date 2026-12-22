# File: pyquaddir_autorefresh.py
"""PyQuadDir v3.6.1 무핸들 폴더 시그니처 펄스, 선택 소프트 갱신 및 3분기 외부 변경 알림 코디네이터."""

from __future__ import annotations

from collections.abc import Callable
import hashlib
import os
from pathlib import Path
import time
from typing import Any

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

WINDOWS_SANS_FONTS = '"Malgun Gothic", "Segoe UI"'
LARGE_FOLDER_COUNT_CAP = 10000
SELF_SAVE_SUPPRESS_SEC = 2.0

_CLOUD_PATH_KEYWORDS: tuple[str, ...] = (
    "내 드라이브",
    "공유 문서함",
    "my drive",
    "shared drives",
    "onedrive",
    "dropbox",
)


def _norm_path_key(path_val: Path | str | None) -> str:
    """경로를 Windows 대소문자 무시 및 절대 정규화 문자열 키로 변환한다."""
    if path_val is None:
        return ""
    raw = str(path_val).strip()
    if not raw:
        return ""
    try:
        resolved = str(Path(raw).resolve())
    except OSError:
        resolved = raw
    return os.path.normcase(os.path.normpath(resolved))


def _stat_file_fingerprint(path_val: Path | str | None) -> tuple[int, int] | None:
    """일반 파일의 (size, mtime_ns) 지문을 반환한다. 없거나 디렉터리면 None을 반환한다."""
    if path_val is None:
        return None
    raw = str(path_val).strip()
    if not raw:
        return None
    try:
        p = Path(raw)
        if not p.is_file():
            return None
        st = p.stat()
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def is_cloud_or_slow_path(path: Path | str) -> bool:
    """G:\\ 가상 드라이브, Google Drive 폴더, 클라우드 동기화 폴더 및 UNC 네트워크 경로를 판별한다."""
    raw = str(path).strip()
    if not raw:
        return False
    if raw.startswith(("\\\\", "//")):
        return True
    if len(raw) >= 2 and raw[1] == ":" and raw[0].upper() == "G":
        return True
    lowered = raw.lower()
    return any(keyword in lowered for keyword in _CLOUD_PATH_KEYWORDS)


def compute_folder_signature(
    path: Path | str,
    *,
    max_entries: int = 2000,
) -> tuple[Any, ...] | None:
    """os.scandir 1패스로 즉시 핸들을 닫아 핸들 락 없이 폴더 상태 시그니처를 계산한다.

    - 항목 수 <= max_entries: ("full", count, max_mtime_ns, blake2b_8byte_digest)
    - 항목 수 >  max_entries: ("large", dir_stat.st_mtime_ns, count_capped)
    """
    try:
        target = Path(path)
        dir_stat = target.stat()
    except OSError:
        return None

    entries_meta: list[tuple[str, int, int]] = []
    count = 0
    hard_cap = max(max_entries + 1, LARGE_FOLDER_COUNT_CAP)

    try:
        with os.scandir(target) as it:
            for entry in it:
                count += 1
                if count <= max_entries:
                    try:
                        st = entry.stat(follow_symlinks=False)
                        entries_meta.append((entry.name, st.st_size, st.st_mtime_ns))
                    except OSError:
                        entries_meta.append((entry.name, -1, 0))
                elif count >= hard_cap:
                    break
    except OSError:
        return None

    if count > max_entries:
        return ("large", dir_stat.st_mtime_ns, count)

    entries_meta.sort(key=lambda item: item[0])
    hasher = hashlib.blake2b(digest_size=8)
    max_mtime_ns = dir_stat.st_mtime_ns

    for name, size, mtime_ns in entries_meta:
        if mtime_ns > max_mtime_ns:
            max_mtime_ns = mtime_ns
        token = f"{name}\x00{size}\x00{mtime_ns}\n".encode("utf-8", errors="surrogatepass")
        hasher.update(token)

    return ("full", count, max_mtime_ns, hasher.digest())


class ExternalChangeBanner(QFrame):
    """열려 있는 미리보기·편집기 파일이 외부에서 변경되었을 때 표시하는 비차단 상단 배너."""

    def __init__(self, dark_mode: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ExternalChangeBanner")
        self._dark_mode = bool(dark_mode)
        self._dirty_mode = False
        self._on_reload: Callable[[], Any] | None = None
        self._on_keep: Callable[[], Any] | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 7, 12, 7)
        layout.setSpacing(8)

        self.message_label = QLabel("", self)
        self.message_label.setObjectName("ExternalChangeMessage")
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label, 1)

        self.reload_btn = QPushButton("다시 불러오기", self)
        self.reload_btn.setObjectName("ExternalChangeReloadBtn")
        self.reload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reload_btn.clicked.connect(self._handle_reload_clicked)
        layout.addWidget(self.reload_btn)

        self.dismiss_btn = QPushButton("닫기", self)
        self.dismiss_btn.setObjectName("ExternalChangeDismissBtn")
        self.dismiss_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dismiss_btn.clicked.connect(self._handle_keep_or_close_clicked)
        layout.addWidget(self.dismiss_btn)

        self._apply_scoped_qss()
        self.hide()

    @property
    def is_dirty_warning(self) -> bool:
        return self._dirty_mode

    def set_theme_mode(self, dark: bool) -> None:
        """전역 스타일시트를 건드리지 않고 배너 자체 스코프 QSS만 갱신한다."""
        self._dark_mode = bool(dark)
        self._apply_scoped_qss()

    def _apply_scoped_qss(self) -> None:
        if self._dirty_mode:
            if self._dark_mode:
                bg, fg, border, btn_bg, btn_fg = "#2D2314", "#F6C165", "#664D22", "#3A2E1B", "#ECEFF4"
            else:
                bg, fg, border, btn_bg, btn_fg = "#FFF4DF", "#995800", "#F3D19C", "#FFFFFF", "#161922"
        else:
            if self._dark_mode:
                bg, fg, border, btn_bg, btn_fg = "#17253B", "#8CC0FF", "#28446E", "#22334F", "#ECEFF4"
            else:
                bg, fg, border, btn_bg, btn_fg = "#EBF2FF", "#1D4ED8", "#BFD4FF", "#FFFFFF", "#161922"

        self.setStyleSheet(
            f"""
            QFrame#ExternalChangeBanner {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 8px;
                font-family: {WINDOWS_SANS_FONTS};
            }}
            QFrame#ExternalChangeBanner QLabel#ExternalChangeMessage {{
                color: {fg};
                background-color: transparent;
                border: none;
                font-size: 12px;
                font-weight: 600;
            }}
            QFrame#ExternalChangeBanner QPushButton {{
                background-color: {btn_bg};
                color: {btn_fg};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 3px 10px;
                font-size: 12px;
                font-weight: 600;
            }}
            """
        )

    def show_notice(
        self,
        message: str,
        *,
        dirty: bool = False,
        on_reload: Callable[[], Any] | None = None,
        on_keep: Callable[[], Any] | None = None,
    ) -> None:
        """미저장 수정 여부(dirty)에 맞춰 정보 배너 또는 충돌 보호 배너를 노출한다."""
        self._dirty_mode = bool(dirty)
        self._on_reload = on_reload
        self._on_keep = on_keep

        clean_msg = message.strip()
        if self._dirty_mode:
            if "외부 변경 감지됨" not in clean_msg:
                display_txt = f"● 외부 변경 감지됨 — {clean_msg}" if clean_msg else "● 외부 변경 감지됨"
            elif not clean_msg.startswith("●"):
                display_txt = f"● {clean_msg}"
            else:
                display_txt = clean_msg
            self.reload_btn.setText("최신 파일 다시 읽기")
            self.dismiss_btn.setText("내 수정본 유지")
        else:
            display_txt = clean_msg or "외부에서 파일이 수정되었습니다."
            self.reload_btn.setText("다시 불러오기")
            self.dismiss_btn.setText("닫기")

        self.message_label.setText(display_txt)
        self._apply_scoped_qss()
        self.show()

    def hide_banner(self) -> None:
        """배너를 숨기고 콜백 참조를 정리한다."""
        self._on_reload = None
        self._on_keep = None
        self.hide()

    def _handle_reload_clicked(self) -> None:
        cb = self._on_reload
        self.hide_banner()
        if callable(cb):
            cb()

    def _handle_keep_or_close_clicked(self) -> None:
        cb = self._on_keep
        self.hide_banner()
        if callable(cb):
            cb()


class AutoRefreshCoordinator(QObject):
    """4분할 탐색기 폴더 시그니처 비교 및 내장 뷰어/편집기 3분기 자동 새로고침 코디네이터."""

    file_mutated = pyqtSignal(str, str)

    def __init__(
        self,
        main_window: Any,
        *,
        local_interval_sec: float = 2.5,
        cloud_interval_sec: float = 6.0,
        stabilize_ms: int = 300,
        pulse_ms: int = 1000,
    ) -> None:
        super().__init__(main_window if isinstance(main_window, QObject) else None)
        self._main_window = main_window
        self._local_interval_sec = max(0.2, float(local_interval_sec))
        self._cloud_interval_sec = max(0.5, float(cloud_interval_sec))
        self._stabilize_ms = max(20, int(stabilize_ms))
        self._pulse_ms = max(100, int(pulse_ms))

        self._is_shutdown = False
        self._deferred_refresh = False

        # norm_dir -> (signature_tuple, last_checked_monotonic)
        self._folder_cache: dict[str, tuple[tuple[Any, ...], float]] = {}
        # norm_file -> (size, mtime_ns, expires_monotonic)
        self._self_save_records: dict[str, tuple[int, int, float]] = {}

        self._inspectors: list[Any] = []
        # id(pane) -> (norm_file, size, mtime_ns)
        self._inspector_baselines: dict[int, tuple[str, int, int]] = {}
        # id(pane) -> (QTimer, norm_file, candidate_fp)
        self._pending_stabilizers: dict[int, tuple[QTimer, str, tuple[int, int]]] = {}

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(self._pulse_ms)
        self._pulse_timer.timeout.connect(self._on_pulse_tick)

        self.file_mutated.connect(self._on_file_mutated_signal)

        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.applicationStateChanged.connect(self._on_application_state_changed)

    def _on_file_mutated_signal(self, saved_path: str, source_path: str) -> None:
        self.notify_file_mutated(saved_path, source_path)

    def _on_application_state_changed(self, state: Qt.ApplicationState) -> None:
        if self._is_shutdown:
            return
        if state == Qt.ApplicationState.ApplicationActive:
            self.on_window_shown()

    def on_window_shown(self) -> None:
        """창 활성화 복귀 또는 WorkDesk Alt+2 탭 표시 시 즉시 점검하고 펄스를 기동한다."""
        if self._is_shutdown:
            return
        self.check_visible_panes(force=True)
        self.check_open_inspectors(force=True)
        if not self._pulse_timer.isActive():
            self._pulse_timer.start()

    def _on_pulse_tick(self) -> None:
        if self._is_shutdown:
            return
        self.check_visible_panes(force=False)
        self.check_open_inspectors(force=False)

    @staticmethod
    def _iter_pane_tabs(pane: Any) -> tuple[Any, list[Any]]:
        """패널에서 (현재 활성 탭, 전체 탭 리스트)를 추출한다."""
        cur_fn = getattr(pane, "current_tab", None)
        active_tab = cur_fn() if callable(cur_fn) else None

        tabs: list[Any] = []
        tw = getattr(pane, "tab_widget", None)
        count_fn = getattr(tw, "count", None)
        widget_fn = getattr(tw, "widget", None)

        if callable(count_fn) and callable(widget_fn):
            for idx in range(int(count_fn())):
                t = widget_fn(idx)
                if t is not None:
                    tabs.append(t)
        elif isinstance(tw, (list, tuple)):
            tabs.extend(t for t in tw if t is not None)

        if active_tab is not None and active_tab not in tabs:
            tabs.append(active_tab)
        return active_tab, tabs

    def is_user_interacting(self) -> bool:
        """드래그, 컨텍스트 팝업, 모달, 인라인 이름 바꾸기 중이면 True를 반환한다."""
        app = QApplication.instance()
        if isinstance(app, QApplication):
            if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                return True
            if QApplication.activePopupWidget() is not None:
                return True
            if QApplication.activeModalWidget() is not None:
                return True

        panes = getattr(self._main_window, "panes", None) or []
        for pane in panes:
            active_tab, _ = self._iter_pane_tabs(pane)
            if active_tab is None:
                continue
            stack = getattr(active_tab, "stack", None)
            cur_widget_fn = getattr(stack, "currentWidget", None)
            view = cur_widget_fn() if callable(cur_widget_fn) else None
            if isinstance(view, QAbstractItemView):
                if view.state() == QAbstractItemView.State.EditingState:
                    return True
            else:
                state_fn = getattr(view, "state", None)
                if callable(state_fn) and state_fn() == QAbstractItemView.State.EditingState:
                    return True
        return False

    def notify_file_mutated(self, saved_path: str, source_path: str = "") -> int:
        """내부 편집·사본 저장 직후 부모 폴더가 일치하는 활성 탭만 즉시 소프트 갱신한다."""
        if self._is_shutdown or not saved_path:
            return 0

        now_mono = time.monotonic()
        saved_norm = _norm_path_key(saved_path)
        fp = _stat_file_fingerprint(saved_path)
        if saved_norm and fp is not None:
            self._self_save_records[saved_norm] = (fp[0], fp[1], now_mono + SELF_SAVE_SUPPRESS_SEC)

        affected_dirs: dict[str, str] = {}
        saved_parent = str(Path(saved_path).parent)
        saved_parent_norm = _norm_path_key(saved_parent)
        if saved_parent_norm:
            affected_dirs[saved_parent_norm] = saved_parent

        if source_path:
            src_parent = str(Path(source_path).parent)
            src_parent_norm = _norm_path_key(src_parent)
            if src_parent_norm and src_parent_norm not in affected_dirs:
                affected_dirs[src_parent_norm] = src_parent

        is_new_copy = bool(source_path and saved_norm and saved_norm != _norm_path_key(source_path))
        refreshed_active = 0
        panes = getattr(self._main_window, "panes", None) or []

        for pane in panes:
            active_tab, all_tabs = self._iter_pane_tabs(pane)
            for tab in all_tabs:
                tab_path = str(getattr(tab, "current_path", "") or "")
                tab_dir_norm = _norm_path_key(tab_path)
                if not tab_dir_norm or tab_dir_norm not in affected_dirs:
                    continue

                if tab is active_tab:
                    refresh_fn = getattr(tab, "refresh_preserving_view", None)
                    if callable(refresh_fn):
                        refresh_fn()
                        refreshed_active += 1
                    tab._needs_auto_refresh = False

                    if is_new_copy and tab_dir_norm == saved_parent_norm:
                        sel_fn = getattr(tab, "select_specific_file", None)
                        if callable(sel_fn):
                            QTimer.singleShot(
                                50,
                                lambda fn=sel_fn, target=saved_path: (not self._is_shutdown) and fn(target),
                            )
                else:
                    tab._needs_auto_refresh = True

        # 갱신된 폴더의 캐시 시그니처 즉시 동기화
        for d_norm, d_raw in affected_dirs.items():
            sig = compute_folder_signature(d_raw)
            if sig is not None:
                self._folder_cache[d_norm] = (sig, now_mono)

        # 열려 있는 Inspector가 방금 저장한 파일을 보고 있다면 기준 지문을 갱신하고 배너를 숨긴다.
        for pane in list(self._inspectors):
            target_norm = _norm_path_key(getattr(pane, "current_target_path", ""))
            if target_norm and target_norm == saved_norm:
                self._cancel_stabilizer(id(pane))
                if fp is not None:
                    self._inspector_baselines[id(pane)] = (saved_norm, fp[0], fp[1])
                banner = getattr(pane, "external_change_banner", None)
                if banner is not None and callable(getattr(banner, "hide_banner", None)):
                    banner.hide_banner()

        return refreshed_active

    def check_visible_panes(self, force: bool = False) -> int:
        """보이는 활성 탭 폴더의 시그니처 변화를 점검해 변경된 탭만 소프트 갱신한다."""
        if self._is_shutdown:
            return 0
        if self.is_user_interacting():
            self._deferred_refresh = True
            return 0

        effective_force = bool(force or self._deferred_refresh)
        self._deferred_refresh = False
        now_mono = time.monotonic()

        # norm_dir -> (raw_path, active_tabs, inactive_tabs)
        grouped: dict[str, tuple[str, list[Any], list[Any]]] = {}
        panes = getattr(self._main_window, "panes", None) or []

        for pane in panes:
            active_tab, all_tabs = self._iter_pane_tabs(pane)
            if active_tab is not None:
                raw_p = str(getattr(active_tab, "current_path", "") or "")
                d_norm = _norm_path_key(raw_p)
                if d_norm:
                    entry = grouped.setdefault(d_norm, (raw_p, [], []))
                    entry[1].append(active_tab)

            for tab in all_tabs:
                if tab is active_tab:
                    continue
                raw_bg = str(getattr(tab, "current_path", "") or "")
                bg_norm = _norm_path_key(raw_bg)
                if bg_norm in grouped:
                    grouped[bg_norm][2].append(tab)

        refreshed_tabs = 0
        for d_norm, (raw_path, active_tabs, inactive_tabs) in grouped.items():
            # 비활성 상태에서 더티 마킹되었던 탭이 이제 활성 탭이 된 경우 즉시 갱신
            flagged_tabs = [t for t in active_tabs if getattr(t, "_needs_auto_refresh", False)]
            for ft in flagged_tabs:
                r_fn = getattr(ft, "refresh_preserving_view", None)
                if callable(r_fn):
                    r_fn()
                    refreshed_tabs += 1
                ft._needs_auto_refresh = False

            cached = self._folder_cache.get(d_norm)
            if cached is not None and not effective_force and not flagged_tabs:
                interval = (
                    self._cloud_interval_sec
                    if is_cloud_or_slow_path(raw_path)
                    else self._local_interval_sec
                )
                if (now_mono - cached[1]) < interval:
                    continue

            new_sig = compute_folder_signature(raw_path)
            if new_sig is None:
                continue

            if cached is None:
                self._folder_cache[d_norm] = (new_sig, now_mono)
                continue

            old_sig = cached[0]
            self._folder_cache[d_norm] = (new_sig, now_mono)
            if new_sig != old_sig:
                for tab in active_tabs:
                    if tab in flagged_tabs:
                        continue
                    r_fn = getattr(tab, "refresh_preserving_view", None)
                    if callable(r_fn):
                        r_fn()
                        refreshed_tabs += 1
                    tab._needs_auto_refresh = False
                for bg_tab in inactive_tabs:
                    bg_tab._needs_auto_refresh = True

        return refreshed_tabs

    def register_inspector(self, pane: Any) -> None:
        if pane is None or pane in self._inspectors:
            return
        self._inspectors.append(pane)
        target = str(getattr(pane, "current_target_path", "") or "")
        if target:
            self.record_inspector_target(pane, target)

    def unregister_inspector(self, pane: Any) -> None:
        pid = id(pane)
        self._cancel_stabilizer(pid)
        self._inspector_baselines.pop(pid, None)
        if pane in self._inspectors:
            self._inspectors.remove(pane)

    def record_inspector_target(self, pane: Any, path_str: str) -> None:
        """뷰어에 새 파일이 로드되었을 때 초기 기준 (size, mtime_ns) 지문을 기록한다."""
        pid = id(pane)
        self._cancel_stabilizer(pid)
        norm = _norm_path_key(path_str)
        fp = _stat_file_fingerprint(path_str)
        if norm and fp is not None:
            self._inspector_baselines[pid] = (norm, fp[0], fp[1])
        else:
            self._inspector_baselines.pop(pid, None)

        banner = getattr(pane, "external_change_banner", None)
        if banner is not None and callable(getattr(banner, "hide_banner", None)):
            banner.hide_banner()

    def _cancel_stabilizer(self, pane_id: int) -> None:
        existing = self._pending_stabilizers.pop(pane_id, None)
        if existing is not None:
            timer, _, _ = existing
            timer.stop()
            timer.deleteLater()

    @staticmethod
    def _is_inspector_dirty(pane: Any) -> bool:
        doc_editor = getattr(pane, "doc_editor", None)
        if doc_editor is not None:
            changes = getattr(doc_editor, "_changes", None)
            if isinstance(changes, dict) and len(changes) > 0:
                return True

        rich = getattr(pane, "rich", None)
        md_widget = getattr(rich, "md_widget", None) if rich is not None else None
        if md_widget is not None:
            for method_name in ("is_dirty", "has_unsaved_changes"):
                attr = getattr(md_widget, method_name, None)
                if callable(attr) and bool(attr()):
                    return True
                if isinstance(attr, bool) and attr:
                    return True
            if bool(getattr(md_widget, "_dirty", False)):
                return True
            inner_doc = getattr(md_widget, "doc", None)
            if inner_doc is not None and bool(getattr(inner_doc, "is_dirty", False)):
                return True

        return False

    @staticmethod
    def _has_edit_focus(pane: Any) -> bool:
        focus_widget = QApplication.focusWidget()
        candidates: list[Any] = []

        doc_editor = getattr(pane, "doc_editor", None)
        if doc_editor is not None and getattr(doc_editor, "editor", None) is not None:
            candidates.append(doc_editor.editor)

        rich = getattr(pane, "rich", None)
        if rich is not None and getattr(rich, "md_widget", None) is not None:
            candidates.append(rich.md_widget)

        for cand in candidates:
            has_focus_fn = getattr(cand, "hasFocus", None)
            if callable(has_focus_fn) and bool(has_focus_fn()):
                return True
            if focus_widget is not None:
                if focus_widget is cand:
                    return True
                if isinstance(cand, QWidget) and cand.isAncestorOf(focus_widget):
                    return True
        return False

    def _emit_status_message(self, message: str, timeout_ms: int = 2500) -> None:
        show_fn = getattr(self._main_window, "show_status_message", None)
        if not callable(show_fn):
            return
        try:
            show_fn(message, timeout_ms)
        except TypeError:
            show_fn(message)

    def _reload_inspector_now(self, pane: Any, target_path: str) -> None:
        if self._is_shutdown:
            return
        norm = _norm_path_key(target_path)
        fp = _stat_file_fingerprint(target_path)
        if norm and fp is not None:
            self._inspector_baselines[id(pane)] = (norm, fp[0], fp[1])

        saved_page = getattr(pane, "last_page", None)
        inspect_fn = getattr(pane, "inspect_path", None)
        if callable(inspect_fn):
            inspect_fn(target_path)
        if saved_page is not None and hasattr(pane, "last_page"):
            pane.last_page = saved_page

        banner = getattr(pane, "external_change_banner", None)
        if banner is not None and callable(getattr(banner, "hide_banner", None)):
            banner.hide_banner()
        self._emit_status_message("외부 변경 사항이 반영됨")

    def _schedule_stabilized_reload(
        self,
        pane: Any,
        target_path: str,
        norm: str,
        first_fp: tuple[int, int],
    ) -> None:
        pid = id(pane)
        pending = self._pending_stabilizers.get(pid)
        if pending is not None and pending[1] == norm and pending[2] == first_fp:
            return

        self._cancel_stabilizer(pid)
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(self._stabilize_ms)
        timer.timeout.connect(
            lambda p=pane, tp=target_path, nk=norm, fp1=first_fp: self._on_stabilize_timeout(p, tp, nk, fp1)
        )
        self._pending_stabilizers[pid] = (timer, norm, first_fp)
        timer.start()

    def _on_stabilize_timeout(
        self,
        pane: Any,
        target_path: str,
        norm: str,
        first_fp: tuple[int, int],
    ) -> None:
        pid = id(pane)
        self._pending_stabilizers.pop(pid, None)
        if self._is_shutdown or pane not in self._inspectors:
            return
        if _norm_path_key(getattr(pane, "current_target_path", "")) != norm:
            return

        second_fp = _stat_file_fingerprint(target_path)
        if second_fp is None:
            return

        # 대기 중 미저장 편집이 시작되었으면 자동 리로드 대신 보호 배너로 전환
        if self._is_inspector_dirty(pane):
            self._inspector_baselines[pid] = (norm, second_fp[0], second_fp[1])
            banner = getattr(pane, "external_change_banner", None)
            if banner is not None:
                banner.show_notice(
                    "미저장 편집본 보호 중",
                    dirty=True,
                    on_reload=lambda p=pane, tp=target_path: self._reload_inspector_now(p, tp),
                )
            return

        # 외부 쓰기가 아직 진행 중이면 새 지문으로 다시 안정화 대기
        if second_fp != first_fp:
            self._schedule_stabilized_reload(pane, target_path, norm, second_fp)
            return

        self._reload_inspector_now(pane, target_path)

    def check_open_inspectors(self, force: bool = False) -> int:
        """등록된 Inspector들의 디스크 파일 변화를 점검해 3분기(자동 리로드/보류 배너/충돌 배너)로 처리한다."""
        if self._is_shutdown:
            return 0

        now_mono = time.monotonic()
        detected_changes = 0

        for pane in list(self._inspectors):
            pid = id(pane)
            target_path = str(getattr(pane, "current_target_path", "") or "")
            if not target_path:
                continue

            norm = _norm_path_key(target_path)
            curr_fp = _stat_file_fingerprint(target_path)
            if not norm or curr_fp is None:
                continue

            baseline = self._inspector_baselines.get(pid)
            if baseline is None or baseline[0] != norm:
                self._inspector_baselines[pid] = (norm, curr_fp[0], curr_fp[1])
                continue

            if (baseline[1], baseline[2]) == curr_fp:
                continue

            # 자기 저장 억제 윈도우 내 동일 지문이면 이중 리로드 없이 기준선만 동기화
            suppressed = self._self_save_records.get(norm)
            if suppressed is not None:
                sup_size, sup_mtime, exp_mono = suppressed
                if now_mono <= exp_mono and (sup_size, sup_mtime) == curr_fp:
                    self._inspector_baselines[pid] = (norm, curr_fp[0], curr_fp[1])
                    continue
                if now_mono > exp_mono:
                    self._self_save_records.pop(norm, None)

            detected_changes += 1
            dirty = self._is_inspector_dirty(pane)
            edit_focus = self._has_edit_focus(pane)
            banner = getattr(pane, "external_change_banner", None)

            if dirty:
                # 분기 3: 미저장 수정본 보유 -> 자동 리로드 금지 + 주황 경고 배너
                self._cancel_stabilizer(pid)
                self._inspector_baselines[pid] = (norm, curr_fp[0], curr_fp[1])
                if banner is not None:
                    banner.show_notice(
                        "미저장 편집본 보호 중",
                        dirty=True,
                        on_reload=lambda p=pane, tp=target_path: self._reload_inspector_now(p, tp),
                    )
            elif edit_focus:
                # 분기 2: 미수정 상태이나 입력 포커스 활성 -> 자동 리로드 보류 + 정보 배너
                self._cancel_stabilizer(pid)
                self._inspector_baselines[pid] = (norm, curr_fp[0], curr_fp[1])
                if banner is not None:
                    banner.show_notice(
                        "외부에서 파일이 수정되었습니다.",
                        dirty=False,
                        on_reload=lambda p=pane, tp=target_path: self._reload_inspector_now(p, tp),
                    )
            else:
                # 분기 1: 읽기 전용 비포커스 미리보기 -> stabilize_ms 후 2차 확인 뒤 자동 리로드
                self._schedule_stabilized_reload(pane, target_path, norm, curr_fp)

        return detected_changes

    def shutdown(self) -> None:
        """모든 타이머와 애플리케이션 시그널 연결을 안전하게 해제한다 (멱등성 보장)."""
        if self._is_shutdown:
            return
        self._is_shutdown = True

        self._pulse_timer.stop()
        for pid in list(self._pending_stabilizers.keys()):
            self._cancel_stabilizer(pid)

        app = QApplication.instance()
        if isinstance(app, QApplication):
            try:
                app.applicationStateChanged.disconnect(self._on_application_state_changed)
            except (TypeError, RuntimeError):
                pass

        self._inspectors.clear()
        self._inspector_baselines.clear()
        self._folder_cache.clear()
        self._self_save_records.clear()
