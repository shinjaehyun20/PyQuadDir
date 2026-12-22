# File: tests/test_same_pane_tab_move.py
"""같은 패널 내 형제 탭 간 파일 이동/복사(P0: 탭 헤더 직접 드롭 + 우클릭/툴바 메뉴) 테스트."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pyquaddir_work import (
    format_sibling_tab_labels,
    resolve_tab_drop_action,
    same_volume_paths,
    validate_sibling_tab_target,
)


def test_same_volume_and_resolve_action() -> None:
    assert same_volume_paths([r"D:\a\f1.txt", r"d:\b\f2.txt"], r"D:\target") is True
    assert same_volume_paths([r"C:\a\f1.txt"], r"D:\target") is False
    assert same_volume_paths([r"D:\a\f1.txt", r"G:\b\f2.txt"], r"D:\target") is False
    assert same_volume_paths([], r"D:\target") is False

    assert resolve_tab_drop_action([r"D:\a\f1.txt"], r"D:\b") == "move"
    assert resolve_tab_drop_action([r"C:\a\f1.txt"], r"D:\b") == "copy"
    assert resolve_tab_drop_action([r"D:\a\f1.txt"], r"D:\b", ctrl_pressed=True) == "copy"
    assert resolve_tab_drop_action([r"C:\a\f1.txt"], r"D:\b", shift_pressed=True) == "move"


def test_validate_sibling_tab_target_five_gates(tmp_path: Path) -> None:
    src_dir = tmp_path / "BO기획서"
    dst_dir = tmp_path / "이전파일"
    nested_dir = src_dir / "하위폴더"
    src_dir.mkdir()
    dst_dir.mkdir()
    nested_dir.mkdir()

    sample_file = src_dir / "spec.pptx"
    sample_file.write_bytes(b"ppt")
    gsheet_file = src_dir / "WBS.gsheet"
    gsheet_file.write_text('{"doc_id": "123"}', encoding="utf-8")

    # 1. 현재 활성 탭 차단
    ok, reason = validate_sibling_tab_target([str(sample_file)], str(dst_dir), is_active=True)
    assert ok is False and "현재" in reason

    # 2. 비폴더 탭 / 미존재 경로 차단
    ok, reason = validate_sibling_tab_target([str(sample_file)], str(dst_dir), is_folder_tab=False)
    assert ok is False and "폴더 탭" in reason
    ok, reason = validate_sibling_tab_target([str(sample_file)], str(tmp_path / "missing"))
    assert ok is False and "폴더 탭" in reason

    # 3. 빈 원본 차단
    ok, _ = validate_sibling_tab_target([], str(dst_dir))
    assert ok is False

    # 4. 동일 폴더 이동 차단 / 복사는 허용
    ok, reason = validate_sibling_tab_target([str(sample_file)], str(src_dir), mode="move")
    assert ok is False and "같은 폴더" in reason
    ok, _ = validate_sibling_tab_target([str(sample_file)], str(src_dir), mode="copy")
    assert ok is True

    # 5. 폴더 자기 자신·하위 폴더 순환 차단
    ok, reason = validate_sibling_tab_target([str(src_dir)], str(src_dir), mode="move")
    assert ok is False and "하위 폴더" in reason
    ok, reason = validate_sibling_tab_target([str(src_dir)], str(nested_dir), mode="move")
    assert ok is False and "하위 폴더" in reason

    # 6. 정상 형제 탭 이동 허용
    ok, reason = validate_sibling_tab_target([str(sample_file)], str(dst_dir), mode="move")
    assert ok is True and reason == ""

    # 7. Google 문서 바로가기 포인터 타 볼륨 차단 (다른 드라이브가 있을 때만 검증)
    cur_drive = os.path.splitdrive(os.path.abspath(str(gsheet_file)))[0].upper()
    other_drive = "C:\\" if cur_drive != "C:" else "D:\\"
    if os.path.isdir(other_drive):
        ok, reason = validate_sibling_tab_target([str(gsheet_file)], other_drive, mode="copy")
        assert ok is False and "Google" in reason


def test_format_sibling_tab_labels_dedup_and_escape() -> None:
    items = [
        (2, r"D:\ProjA\BO기획서\이전파일"),
        (3, r"D:\ProjA\공통가이드\이전파일"),
        (4, r"D:\ProjA\R&D자료"),
        (5, r"D:\ProjB\R&D\이전파일"),
        (6, r"D:\ProjC\공통가이드\이전파일"),
    ]
    formatted = format_sibling_tab_labels(items)
    labels = [lbl for lbl, _ in formatted]
    assert labels[0] == "탭 2 · BO기획서/이전파일"
    assert labels[1] == r"탭 3 · D:\ProjA\공통가이드\이전파일"
    assert labels[2] == "탭 4 · R&&D자료"
    assert labels[3] == "탭 5 · R&&D/이전파일"
    assert labels[4] == r"탭 6 · D:\ProjC\공통가이드\이전파일"


def test_same_pane_tab_drag_drop_and_menu_qt() -> None:
    probe_code = f"""
import sys
import tempfile
from pathlib import Path

ROOT = Path({str(PROJECT_ROOT)!r})
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QMimeData, QPointF, QTimer, Qt, QUrl
from PyQt6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent
from PyQt6.QtWidgets import QApplication, QMenu

import pyquaddir as mod

with tempfile.TemporaryDirectory(prefix="same_pane_tab_") as tmp:
    root = Path(tmp)
    tab_src = root / "BO기획서"
    tab_dst = root / "이전파일"
    tab_third = root / "01.화면설계서"
    for d in (tab_src, tab_dst, tab_third):
        d.mkdir()
    f_move = tab_src / "move_me.txt"
    f_move.write_text("move-body", encoding="utf-8")
    f_copy = tab_src / "copy_me.txt"
    f_copy.write_text("copy-body", encoding="utf-8")

    mod.set_active_profile(str(root / "profile"))
    errors = []
    original_exec = QApplication.exec

    def check():
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        try:
            pane = win.panes[0]
            # 기존 탭 정리 후 3개 형제 탭 구성
            pane.tab_widget.widget(0).navigate_to(str(tab_src), record_history=False)
            pane.add_new_tab(str(tab_dst))
            pane.add_new_tab(str(tab_third))
            pane.tab_widget.setCurrentIndex(0)
            app.processEvents()

            bar = pane.tab_widget.tabBar()
            assert bar.__class__.__name__ == "ExplorerDropTabBar", bar.__class__.__name__
            assert bar.acceptDrops() is True
            assert bar.changeCurrentOnDrag() is False
            assert bar in win.file_work.bars, "Work.eventFilter must bind to ExplorerDropTabBar"

            # 형제 탭 목적지 목록 확인 (활성 탭 제외)
            src_tab = pane.tab_widget.widget(0)
            siblings = src_tab._sibling_tab_destinations()
            sib_paths = [p for _, p in siblings]
            assert str(tab_src) not in sib_paths
            assert str(tab_dst) in sib_paths
            assert str(tab_third) in sib_paths

            # _add_transfer_actions 메뉴에 같은 패널 다른 탭 섹션 노출 확인
            menu = QMenu()
            src_tab._add_transfer_actions(menu, [str(f_move)], [], sibling_destinations=siblings)
            top_titles = [a.text() for a in menu.actions()]
            assert "다른 탭/패널로 복사" in top_titles, top_titles
            assert "다른 탭/패널로 이동" in top_titles, top_titles
            move_sub = next(a.menu() for a in menu.actions() if a.text() == "다른 탭/패널로 이동")
            move_items = [a.text() for a in move_sub.actions() if a.text()]
            assert any("이전파일" in t for t in move_items), move_items

            # 활성 탭 자기 드롭 차단 검증
            mime_move = QMimeData()
            mime_move.setUrls([QUrl.fromLocalFile(str(f_move))])
            pos0 = QPointF(bar.tabRect(0).center())
            ev_enter0 = QDragEnterEvent(pos0.toPoint(), Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime_move, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            bar.dragEnterEvent(ev_enter0)
            assert not ev_enter0.isAccepted(), "drop onto active tab must be rejected"

            # 비활성 형제 탭(이전파일) 드롭 → 이동 + 활성 탭 유지
            pos1 = QPointF(bar.tabRect(1).center())
            ev_enter1 = QDragEnterEvent(pos1.toPoint(), Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime_move, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            bar.dragEnterEvent(ev_enter1)
            assert ev_enter1.isAccepted(), "drop onto sibling tab must be accepted"
            assert bar._badge_label is not None
            assert bool(bar._badge_label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)) is True

            ev_drop1 = QDropEvent(pos1, Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime_move, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            bar.dropEvent(ev_drop1)
            app.processEvents()
            assert pane.tab_widget.currentIndex() == 0, "active tab must not switch on direct drop"
            assert not f_move.exists() and (tab_dst / "move_me.txt").exists()
            assert not bar._badge_label.isVisible()

            # Ctrl+드롭 → 복사 + 활성 탭 유지
            mime_copy = QMimeData()
            mime_copy.setUrls([QUrl.fromLocalFile(str(f_copy))])
            ev_move2 = QDragMoveEvent(pos1.toPoint(), Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime_copy, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier)
            bar.dragMoveEvent(ev_move2)
            assert ev_move2.isAccepted()
            assert ev_move2.dropAction() == Qt.DropAction.CopyAction

            ev_drop2 = QDropEvent(pos1, Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime_copy, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier)
            bar.dropEvent(ev_drop2)
            app.processEvents()
            assert pane.tab_widget.currentIndex() == 0
            assert f_copy.exists() and (tab_dst / "copy_me.txt").exists()

            # dragLeaveEvent 후 상태·배지 정리 확인
            ev_hover = QDragEnterEvent(pos1.toPoint(), Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime_copy, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            bar.dragEnterEvent(ev_hover)
            bar.dragLeaveEvent(QDragLeaveEvent())
            assert bar._drop_index == -1
            assert not bar._badge_label.isVisible()
        except Exception as exc:
            errors.append(repr(exc))
        finally:
            win.close()
            app.quit()

    def patched_exec():
        QTimer.singleShot(120, check)
        return original_exec()

    QApplication.exec = staticmethod(patched_exec)
    mod.run_pyqt6_app()
    assert not errors, errors
"""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["QDIR_NO_AUTO_INSTALL"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", probe_code],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"


def test_move_tab_to_other_panel_qt() -> None:
    probe_code = f"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path({str(PROJECT_ROOT)!r})
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEvent, QPoint, QPointF, QTimer, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

import pyquaddir as mod

with tempfile.TemporaryDirectory(prefix="cross_pane_tab_") as tmp:
    root = Path(tmp)
    d1 = root / "BO기획서"
    d2 = root / "이전파일"
    d3 = root / "검수자료"
    for d in (d1, d2, d3):
        d.mkdir()

    mod.set_active_profile(str(root / "profile"))
    errors = []
    original_exec = QApplication.exec

    def check():
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        try:
            win.show()
            win.resize(1200, 800)
            app.processEvents()
            pane0, pane1 = win.panes[0], win.panes[1]
            pane0.tab_widget.widget(0).navigate_to(str(d1), record_history=False)
            tab_move = pane0.add_new_tab(str(d2))
            tab_move.set_view_mode("list")
            pane1.tab_widget.widget(0).navigate_to(str(d3), record_history=False)
            pane0.tab_widget.setCurrentWidget(tab_move)
            app.processEvents()

            fw = win.file_work
            # _pane_at_global_pos 판별 확인
            p1_center = pane1.mapToGlobal(QPoint(pane1.width() // 2, pane1.height() // 2))
            assert fw._pane_at_global_pos(p1_center, exclude=pane0) is pane1
            assert fw._pane_at_global_pos(QPoint(-5000, -5000), exclude=pane0) is None

            # 잠긴 탭 이동 차단 확인
            addons = getattr(win, "_addons_controller", None)
            if addons is not None:
                addons.tab_locks.lock(tab_move, str(d2))
                try:
                    fw.move_tab_to_pane(pane0, tab_move, pane1)
                    raise AssertionError("locked tab move must raise ValueError")
                except ValueError:
                    pass
                addons.tab_locks.unlock(tab_move)

            # Work.eventFilter: 다른 패널 위 드롭 → move_tab_to_pane 호출 (detach 미호출)
            bar0 = pane0.tab_widget.tabBar()
            tab_idx = pane0.tab_widget.indexOf(tab_move)
            press_pt = QPointF(bar0.tabRect(tab_idx).center())
            local_rel = QPointF(bar0.mapFromGlobal(p1_center))
            with patch.object(fw, "move_tab_to_pane", wraps=fw.move_tab_to_pane) as m_move, \
                 patch.object(fw, "detach") as m_detach:
                ev_press = QMouseEvent(
                    QEvent.Type.MouseButtonPress, press_pt, QPointF(bar0.mapToGlobal(press_pt.toPoint())),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                )
                ev_rel = QMouseEvent(
                    QEvent.Type.MouseButtonRelease, local_rel, QPointF(p1_center),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                )
                fw.eventFilter(bar0, ev_press)
                fw.eventFilter(bar0, ev_rel)
                app.processEvents()
                app.processEvents()
                assert m_move.call_count == 1, f"expected move_tab_to_pane, got {{m_move.call_count}}"
                assert m_detach.call_count == 0, f"expected detach not called, got {{m_detach.call_count}}"

            # 이동 결과 확인: pane0에서 제거, pane1에 동일 경로/뷰모드로 활성화
            assert str(d2) not in pane0.get_all_tab_paths()
            assert str(d2) in pane1.get_all_tab_paths()
            assert pane1.current_path() == str(d2)
            assert pane1.current_tab().view_mode == "list"

            # Work.eventFilter: 모든 패널 밖으로 드롭 → 기존 detach 호출
            outside = QPointF(-5000.0, -5000.0)
            bar1 = pane1.tab_widget.tabBar()
            idx1 = pane1.tab_widget.indexOf(pane1.current_tab())
            press1 = QPointF(bar1.tabRect(idx1).center())
            with patch.object(fw, "detach") as m_detach2:
                ev_press2 = QMouseEvent(
                    QEvent.Type.MouseButtonPress, press1, QPointF(bar1.mapToGlobal(press1.toPoint())),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                )
                ev_rel2 = QMouseEvent(
                    QEvent.Type.MouseButtonRelease, QPointF(bar1.mapFromGlobal(outside.toPoint())), outside,
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                )
                fw.eventFilter(bar1, ev_press2)
                fw.eventFilter(bar1, ev_rel2)
                app.processEvents()
                app.processEvents()
                assert m_detach2.call_count == 1, f"expected detach outside panes, got {{m_detach2.call_count}}"
        except Exception as exc:
            errors.append(repr(exc))
        finally:
            win.close()
            app.quit()

    def patched_exec():
        QTimer.singleShot(120, check)
        return original_exec()

    QApplication.exec = staticmethod(patched_exec)
    mod.run_pyqt6_app()
    assert not errors, errors
"""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["QDIR_NO_AUTO_INSTALL"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", probe_code],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
