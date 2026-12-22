# File: tests/test_autorefresh.py
"""PyQuadDir v3.6.1 무핸들 폴더 시그니처, 선택 소프트 갱신 및 3분기 외부 변경 배너 단위 테스트."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import time
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pyquaddir_autorefresh import (
    AutoRefreshCoordinator,
    ExternalChangeBanner,
    compute_folder_signature,
    is_cloud_or_slow_path,
)


def _ensure_qapp() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


class _DummyStack:
    def __init__(self, widget: Any = None) -> None:
        self._widget = widget

    def currentWidget(self) -> Any:
        return self._widget


class _DummyDirectoryTab:
    def __init__(self, current_path: Path | str) -> None:
        self.current_path = str(current_path)
        self.refresh_calls = 0
        self.selected_files: list[str] = []
        self._needs_auto_refresh = False
        self.stack = _DummyStack()

    def refresh_preserving_view(self) -> None:
        self.refresh_calls += 1

    def select_specific_file(self, path_str: str) -> None:
        self.selected_files.append(path_str)


class _DummyTabWidget:
    def __init__(self, tabs: list[_DummyDirectoryTab], active_index: int = 0) -> None:
        self._tabs = list(tabs)
        self._active_index = active_index

    def count(self) -> int:
        return len(self._tabs)

    def widget(self, index: int) -> _DummyDirectoryTab:
        return self._tabs[index]

    def currentWidget(self) -> _DummyDirectoryTab | None:
        if 0 <= self._active_index < len(self._tabs):
            return self._tabs[self._active_index]
        return None


class _DummyPaneWidget:
    def __init__(self, tabs: list[_DummyDirectoryTab], active_index: int = 0) -> None:
        self.tab_widget = _DummyTabWidget(tabs, active_index=active_index)

    def current_tab(self) -> _DummyDirectoryTab | None:
        return self.tab_widget.currentWidget()


class _DummyDocEditor:
    def __init__(self) -> None:
        self._changes: dict[str, Any] = {}
        self.editor: Any = None


class _DummyMdWidget:
    def __init__(self) -> None:
        self._dirty = False
        self._focused = False

    def is_dirty(self) -> bool:
        return self._dirty

    def hasFocus(self) -> bool:
        return self._focused


class _DummyRichContainer:
    def __init__(self) -> None:
        self.md_widget = _DummyMdWidget()


class _DummyInspectorPane:
    def __init__(self, dark_mode: bool = True) -> None:
        self.current_target_path = ""
        self.inspect_calls: list[str] = []
        self.doc_editor = _DummyDocEditor()
        self.rich = _DummyRichContainer()
        self.external_change_banner = ExternalChangeBanner(dark_mode=dark_mode)
        self.last_page = 1

    def inspect_path(self, path_str: str) -> None:
        self.current_target_path = path_str
        self.inspect_calls.append(path_str)


class _DummyMainWindow:
    def __init__(self, panes: list[_DummyPaneWidget]) -> None:
        self.panes = panes
        self.status_messages: list[str] = []

    def show_status_message(self, msg: str, timeout: int = 0) -> None:
        self.status_messages.append(msg)


def test_signature_handle_free_and_folder_rename(tmp_path: Path) -> None:
    """폴더 시그니처 계산 직후 핸들 락 없이 폴더 이름 변경이 성공하고 변경·대형 폴더 분기가 동작해야 한다."""
    app = _ensure_qapp()
    assert app is not None

    assert is_cloud_or_slow_path(r"G:\내 드라이브\01. Projects") is True
    assert is_cloud_or_slow_path(r"\\nas-server\shared\docs") is True
    assert is_cloud_or_slow_path(r"D:\workspace\projects\active") is False

    work_dir = tmp_path / "alpha_folder"
    work_dir.mkdir()
    sample_file = work_dir / "note.md"
    sample_file.write_text("initial", encoding="utf-8")

    sig1 = compute_folder_signature(work_dir)
    assert sig1 is not None and sig1[0] == "full" and sig1[1] == 1

    # 파일 내용 변경 시 시그니처 즉시 변화 감지
    sample_file.write_text("modified content", encoding="utf-8")
    sig2 = compute_folder_signature(work_dir)
    assert sig2 is not None and sig2 != sig1

    # 대형 폴더(max_entries=3 초과) 고속 분기 확인
    for idx in range(5):
        (work_dir / f"extra_{idx}.txt").write_text(str(idx), encoding="utf-8")
    large_sig = compute_folder_signature(work_dir, max_entries=3)
    assert large_sig is not None and large_sig[0] == "large" and large_sig[2] == 6

    # os.scandir 핸들이 즉시 닫혔으므로 Windows에서도 폴더 rename이 WinError 32 없이 성공해야 함
    renamed_dir = tmp_path / "alpha_folder_renamed"
    work_dir.rename(renamed_dir)
    assert renamed_dir.is_dir()


def test_notify_file_mutated_targets_only_matching_tabs(tmp_path: Path) -> None:
    """폴더 A 파일 저장 시 A 활성 탭만 즉시 갱신되고, B 탭은 무호출, A 비활성 탭은 지연 플래그만 설정되어야 한다."""
    app = _ensure_qapp()
    assert app is not None

    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    dir_c = tmp_path / "dir_c"
    for d in (dir_a, dir_b, dir_c):
        d.mkdir()

    file_a = dir_a / "report.md"
    file_a.write_text("saved v1", encoding="utf-8")

    tab_a_active = _DummyDirectoryTab(dir_a)
    tab_c_inactive = _DummyDirectoryTab(dir_c)
    pane_1 = _DummyPaneWidget([tab_a_active, tab_c_inactive], active_index=0)

    tab_b_active = _DummyDirectoryTab(dir_b)
    tab_a_inactive = _DummyDirectoryTab(dir_a)
    pane_2 = _DummyPaneWidget([tab_b_active, tab_a_inactive], active_index=0)

    main_win = _DummyMainWindow([pane_1, pane_2])
    coord = AutoRefreshCoordinator(main_win)
    try:
        refreshed = coord.notify_file_mutated(str(file_a))
        assert refreshed == 1
        assert tab_a_active.refresh_calls == 1
        assert tab_b_active.refresh_calls == 0
        assert tab_c_inactive.refresh_calls == 0
        assert tab_a_inactive.refresh_calls == 0
        assert tab_a_inactive._needs_auto_refresh is True
        assert tab_c_inactive._needs_auto_refresh is False
    finally:
        coord.shutdown()


def test_interaction_guard_defers_refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """사용자 조작 중에는 폴더 갱신을 보류(_deferred_refresh=True)하고 조작 종료 직후 반영해야 한다."""
    app = _ensure_qapp()
    assert app is not None

    dir_a = tmp_path / "interactive_dir"
    dir_a.mkdir()
    target_file = dir_a / "item.txt"
    target_file.write_text("v1", encoding="utf-8")

    tab_a = _DummyDirectoryTab(dir_a)
    main_win = _DummyMainWindow([_DummyPaneWidget([tab_a], active_index=0)])
    coord = AutoRefreshCoordinator(main_win, local_interval_sec=60.0)
    try:
        # 초기 기준 시그니처 등록 (리프레시 0회)
        assert coord.check_visible_panes(force=True) == 0
        assert tab_a.refresh_calls == 0

        # 외부 파일 추가 발생 + 사용자 드래그/이름 편집 진행 중 시뮬레이션
        (dir_a / "new_external.txt").write_text("hello", encoding="utf-8")
        monkeypatch.setattr(coord, "is_user_interacting", lambda: True)

        assert coord.check_visible_panes(force=False) == 0
        assert coord._deferred_refresh is True
        assert tab_a.refresh_calls == 0

        # 사용자 조작 종료 후 다음 펄스에서는 긴 인터벌(60s)을 기다리지 않고 즉시 보류분이 반영되어야 함
        monkeypatch.setattr(coord, "is_user_interacting", lambda: False)
        assert coord.check_visible_panes(force=False) == 1
        assert coord._deferred_refresh is False
        assert tab_a.refresh_calls == 1
    finally:
        coord.shutdown()


def test_inspector_three_branches_and_self_save_suppression(tmp_path: Path) -> None:
    """자기 저장 이중 리로드 억제, 읽기 전용 안정화 자동 리로드, 미저장 편집 충돌 배너 3분기를 검증한다."""
    app = _ensure_qapp()
    assert app is not None

    doc_file = tmp_path / "spec.md"
    doc_file.write_text("initial v1", encoding="utf-8")

    tab = _DummyDirectoryTab(tmp_path)
    main_win = _DummyMainWindow([_DummyPaneWidget([tab], active_index=0)])
    inspector = _DummyInspectorPane(dark_mode=True)
    inspector.current_target_path = str(doc_file)

    coord = AutoRefreshCoordinator(main_win, stabilize_ms=35)
    coord.register_inspector(inspector)
    try:
        # ① 자기 저장 직후 notify_file_mutated 호출 시 이중 리로드 차단 확인
        time.sleep(0.02)
        doc_file.write_text("self saved v2", encoding="utf-8")
        coord.notify_file_mutated(str(doc_file))
        assert coord.check_open_inspectors(force=True) == 0
        QTest.qWait(70)
        assert inspector.inspect_calls == []
        assert inspector.external_change_banner.isHidden() is True

        # ② 읽기 전용(dirty=False, 포커스 없음) 상태에서 외부 수정 시 안정화 대기 후 자동 리로드 확인
        time.sleep(0.02)
        doc_file.write_text("external clean edit v3_longer", encoding="utf-8")
        assert coord.check_open_inspectors(force=True) == 1
        QTest.qWait(90)
        app.processEvents()
        assert inspector.inspect_calls == [str(doc_file)]
        assert "외부 변경 사항이 반영됨" in main_win.status_messages

        # ③ 미저장 수정본 보유(dirty=True) 상태에서 외부 수정 시 자동 리로드 차단 및 주황 경고 배너 확인
        inspector.rich.md_widget._dirty = True
        time.sleep(0.02)
        doc_file.write_text("external conflicting edit v4_even_longer", encoding="utf-8")
        assert coord.check_open_inspectors(force=True) == 1
        QTest.qWait(80)
        app.processEvents()

        # inspect_path가 추가로 호출되지 않았고 배너만 경고 모드로 노출되어야 함
        assert len(inspector.inspect_calls) == 1
        assert inspector.external_change_banner.isHidden() is False
        assert inspector.external_change_banner.is_dirty_warning is True
        assert "외부 변경 감지됨" in inspector.external_change_banner.message_label.text()
        assert inspector.external_change_banner.reload_btn.text() == "최신 파일 다시 읽기"
        assert inspector.external_change_banner.dismiss_btn.text() == "내 수정본 유지"
    finally:
        inspector.external_change_banner.close()
        coord.shutdown()


def test_shutdown_stops_timers_cleanly(tmp_path: Path) -> None:
    """shutdown() 호출 시 펄스·안정화 타이머가 모두 정지되고 반복 호출에도 예외가 없어야 한다."""
    app = _ensure_qapp()
    assert app is not None

    sample = tmp_path / "doc.txt"
    sample.write_text("v1", encoding="utf-8")

    tab = _DummyDirectoryTab(tmp_path)
    main_win = _DummyMainWindow([_DummyPaneWidget([tab], active_index=0)])
    inspector = _DummyInspectorPane()
    inspector.current_target_path = str(sample)

    coord = AutoRefreshCoordinator(main_win, stabilize_ms=250, pulse_ms=120)
    coord.register_inspector(inspector)
    coord.on_window_shown()
    assert coord._pulse_timer.isActive() is True

    time.sleep(0.02)
    sample.write_text("v2_updated_bytes", encoding="utf-8")
    coord.check_open_inspectors(force=True)
    assert len(coord._pending_stabilizers) == 1

    coord.shutdown()
    assert coord._pulse_timer.isActive() is False
    assert len(coord._pending_stabilizers) == 0

    # 중복 shutdown 호출 멱등성 확인
    coord.shutdown()
    inspector.external_change_banner.close()
