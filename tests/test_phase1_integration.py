#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PyQuadDir v3.5.0 Phase 1 Integration & Regression Test Suite (`test_phase1_integration.py`)
===========================================================================================
듀얼 모드(Dual-Mode) 통합 검증 스위트:
  1. [Mode A — AST + Stateful Qt6/Tk Semantic Harness]:
     `PyQt6` / `tkinter` 미설치 CI 샌드박스에서도 실제 `pyquaddir.py`, `q_dir.py`, `pyquaddir_addons.py`,
     `build_exe.py`의 AST 및 런타임 코드를 100% 직접 컴파일·구동하여 다음 계약을 전수 검증합니다:
       - `APP_VERSION == "3.5.0"` 유지 및 `pyquaddir.py` ↔ `q_dir.py` 공통 진입점 확인
       - `build_exe.py`의 `PyQt6` 단일 바인딩 계약, `--hidden-import=pyquaddir_xray_diff`, `packaging_environment()`,
         `--system-msvc-runtime` 보존
       - `pyquaddir_addons.py` 쓰기 안전성 핵심 함수 4종(`_copy_file_exclusive_no_overwrite`, `export_file_list_safe`,
         `export_hash_manifest`, `_execute_two_phase_atomic_renames`) 원형 보존
       - `--profile-dir` 프로필 격리 스냅샷 저장소(`<profile_dir>/snapshots` vs `~/.pyquaddir_snapshots`) 및
         명시적 "기준선 스냅샷 저장" 전 빈 폴더/파일 자동 생성 0건 보장
       - `pyquaddir_xray_diff` 모듈 부재(`ImportError`) 시 무중단 폴백 가드
       - `InspectorPane` `details` 모드 회귀 계약(`btn_diff_mode` 숨김, `img_label` 숨김, `WrapAnywhere`,
         `'액세스한 날짜'` 포함, `320px` 폭 / `<760px` 전체 폭, `btn_close` 클릭 시 상태 복원)
       - `InspectorPane` `preview` 모드 디렉터리 X-Ray 비동기 렌더링(로딩 표시 → 세대 토큰 일치 시 반영, 지연/구버전 토큰 폐기)
       - `InspectorPane` `preview` 모드 파일 인라인 Unified Diff(`btn_diff_mode` 기본 `True`, `NoFocus`) 및
         토글 OFF / 무변경 파일의 기본 미리보기 폴백
       - `PyQuadDirAddonController` `250ms` 디바운스 + `AsyncScanCoordinator` 백그라운드 레이더 스캔,
         파일명 셀(`item(row, 0).text()`) 및 `UserRole` 무오염 + `유형` 컬럼(`[Git M]`, `[Δ M]`, `[Δ N건]`) 배지 표기,
         레이더 갱신 시 다중 선택·포커스 행·스크롤 위치 완벽 보존
       - `"Δ 변경된 항목만 보기 (Ctrl+Shift+D)"` 필터 토글, `도구 ▾` / 우클릭 메뉴 4종 액션,
         모달리스 Diff 상세 다이얼로그(`Ctrl+D`) 및 클립보드 변경 비교 복사
       - Tkinter 폴백(`install_tk_addons`, `_tk_save_snapshot`, `_tk_show_change_summary`) 및 `atexit` / `closeEvent`
         `AsyncScanCoordinator.shutdown()` 정상 정리
  2. [Mode B — Real PyQt6 Offscreen GUI Subprocess Probe]:
     호스트에 `PyQt6`가 설치되어 있으면(`importlib.util.find_spec("PyQt6") is not None`),
     `QT_QPA_PLATFORM=offscreen` 격리 서브프로세스에서 실제 `QApplication`, `QTimer`, `QTest.mouseClick`,
     `780x420` 스크롤바/레이아웃 기하 및 X-Ray/Diff 이벤트를 `pyquaddir`·`q_dir` 양쪽 엔트리포인트에 대해 자동 검증합니다.
"""

from __future__ import annotations

import ast
import atexit
from concurrent.futures import Future, ThreadPoolExecutor
import difflib
import hashlib
import html
import importlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from typing import Any, Callable, Dict, List, Optional, Tuple
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if (HERE.parent / "pyquaddir.py").is_file() else HERE
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

HAS_PYQT6 = importlib.util.find_spec("PyQt6") is not None
HAS_REAL_XRAY_MODULE = importlib.util.find_spec("pyquaddir_xray_diff") is not None


# ===========================================================================
# 0. 명세 충실형 참조 `pyquaddir_xray_diff` 스텁 빌더
#    (실제 모듈이 아직 배치되지 않은 단독 실행 환경이나 결정론적 레이스 테스트에서 활용)
# ===========================================================================
def build_reference_xray_diff_module(
    artificial_xray_delay_map: Optional[Dict[str, float]] = None,
) -> types.ModuleType:
    mod = types.ModuleType("pyquaddir_xray_diff")
    mod.scan_calls: List[str] = []  # type: ignore[attr-defined]
    mod.xray_calls: List[str] = []  # type: ignore[attr-defined]
    mod.diff_calls: List[str] = []  # type: ignore[attr-defined]
    mod.shutdown_count = 0  # type: ignore[attr-defined]

    def _norm(p: str) -> str:
        return os.path.normpath(str(p))

    def _key_for_dir(dir_path: str) -> str:
        norm = os.path.normcase(_norm(dir_path))
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]

    class SnapshotStore:
        def __init__(self, storage_dir: str) -> None:
            self.storage_dir = Path(_norm(storage_dir))

        def _snap_file(self, dir_path: str) -> Path:
            return self.storage_dir / f"{_key_for_dir(dir_path)}.json"

        def has_snapshot(self, dir_path: str) -> bool:
            return self._snap_file(dir_path).is_file()

        def get_snapshot_meta(self, dir_path: str) -> Optional[Dict[str, Any]]:
            sf = self._snap_file(dir_path)
            if not sf.is_file():
                return None
            data = json.loads(sf.read_text(encoding="utf-8"))
            return data.get("meta")

        def save_snapshot(self, dir_path: str) -> Dict[str, Any]:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            root = Path(_norm(dir_path))
            files_map: Dict[str, Dict[str, Any]] = {}
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d != ".git"]
                for fn in filenames:
                    fp = Path(dirpath) / fn
                    if fp.is_symlink():
                        continue
                    rel = fp.relative_to(root).as_posix()
                    raw = fp.read_bytes()
                    files_map[rel] = {
                        "size": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "text": raw.decode("utf-8", errors="replace"),
                    }
            meta = {
                "root_dir": str(root),
                "file_count": len(files_map),
                "saved_at": time.time(),
            }
            self._snap_file(dir_path).write_text(
                json.dumps({"meta": meta, "files": files_map}, ensure_ascii=False, indent=2),
                encoding="utf-8",
             newline="\n")
            return meta

        def delete_snapshot(self, dir_path: str) -> bool:
            sf = self._snap_file(dir_path)
            if sf.is_file():
                sf.unlink()
                return True
            return False

        def find_covering_snapshot_dir(self, path: str) -> Optional[str]:
            if not self.storage_dir.is_dir():
                return None
            curr = Path(_norm(path))
            if curr.is_file():
                curr = curr.parent
            while True:
                if self.has_snapshot(str(curr)):
                    return str(curr)
                if curr.parent == curr:
                    break
                curr = curr.parent
            return None

        def compare_directory(self, dir_path: str) -> Optional[Dict[str, Any]]:
            cov = self.find_covering_snapshot_dir(dir_path)
            if not cov:
                return None
            snap_data = json.loads(self._snap_file(cov).read_text(encoding="utf-8"))
            base_root = Path(cov)
            sub_root = Path(_norm(dir_path))
            rel_prefix = "" if sub_root == base_root else sub_root.relative_to(base_root).as_posix() + "/"

            old_files: Dict[str, Dict[str, Any]] = {}
            for rel, info in snap_data.get("files", {}).items():
                if not rel_prefix:
                    old_files[rel] = info
                elif rel.startswith(rel_prefix):
                    old_files[rel[len(rel_prefix) :]] = info

            curr_files: Dict[str, Dict[str, Any]] = {}
            if sub_root.is_dir():
                for dirpath, dirnames, filenames in os.walk(sub_root):
                    dirnames[:] = [d for d in dirnames if d != ".git"]
                    for fn in filenames:
                        fp = Path(dirpath) / fn
                        if fp.is_symlink():
                            continue
                        rel = fp.relative_to(sub_root).as_posix()
                        raw = fp.read_bytes()
                        curr_files[rel] = {
                            "size": len(raw),
                            "sha256": hashlib.sha256(raw).hexdigest(),
                            "text": raw.decode("utf-8", errors="replace"),
                        }

            changed_status: Dict[str, str] = {}
            for rel, c_info in curr_files.items():
                if rel not in old_files:
                    changed_status[rel] = "+"
                elif c_info["sha256"] != old_files[rel]["sha256"]:
                    changed_status[rel] = "M"
            for rel in old_files:
                if rel not in curr_files:
                    changed_status[rel] = "D"
            return {" statuses": changed_status, "old_files": old_files, "curr_files": curr_files, "changed": changed_status}

    def scan_directory_change_radar(
        dir_path: str,
        snapshot_store: Optional[SnapshotStore] = None,
        prefer_snapshot: bool = False,
    ) -> Optional[Dict[str, Any]]:
        norm_d = _norm(dir_path)
        mod.scan_calls.append(norm_d)  # type: ignore[attr-defined]
        root = Path(norm_d)
        if not root.is_dir():
            return None

        # Optional lightweight Git status marker support via `.mock_git_status.json` or SnapshotStore
        git_marker = root / ".mock_git_status.json"
        if git_marker.is_file() and not prefer_snapshot:
            git_map: Dict[str, str] = json.loads(git_marker.read_text(encoding="utf-8"))
            direct_files: Dict[str, str] = {}
            folder_counts: Dict[str, int] = {}
            for rel, code in git_map.items():
                parts = rel.replace("\\", "/").split("/")
                if len(parts) == 1:
                    direct_files[parts[0]] = code
                else:
                    folder_counts[parts[0]] = folder_counts.get(parts[0], 0) + 1
            return {
                "engine": "git",
                "direct_file_badges": direct_files,
                "direct_folder_counts": folder_counts,
                "direct_folder_badges": {k: f"Δ {v}" for k, v in folder_counts.items()},
                "changed_rel_paths": list(git_map.keys()),
                "total_changed": len(git_map),
            }

        if snapshot_store is not None:
            cmp_res = snapshot_store.compare_directory(norm_d)
            if cmp_res is not None:
                changed = cmp_res["changed"]
                direct_files = {}
                folder_counts = {}
                for rel, code in changed.items():
                    parts = rel.split("/")
                    if len(parts) == 1:
                        direct_files[parts[0]] = code
                    else:
                        folder_counts[parts[0]] = folder_counts.get(parts[0], 0) + 1
                return {
                    "engine": "snapshot",
                    "direct_file_badges": direct_files,
                    "direct_folder_counts": folder_counts,
                    "direct_folder_badges": {k: f"Δ {v}" for k, v in folder_counts.items()},
                    "changed_rel_paths": list(changed.keys()),
                    "total_changed": len(changed),
                }
        return None

    def compute_file_diff_bundle(
        file_path: str,
        snapshot_store: Optional[SnapshotStore] = None,
        prefer_snapshot: bool = False,
    ) -> Optional[Dict[str, Any]]:
        norm_f = _norm(file_path)
        mod.diff_calls.append(norm_f)  # type: ignore[attr-defined]
        fp = Path(norm_f)
        if not fp.is_file():
            return None

        git_base = fp.parent / f".mock_git_base_{fp.name}"
        if git_base.is_file() and not prefer_snapshot:
            old_text = git_base.read_text(encoding="utf-8")
            new_text = fp.read_text(encoding="utf-8")
            if old_text == new_text:
                return None
            udiff = "".join(
                difflib.unified_diff(
                    old_text.splitlines(keepends=True),
                    new_text.splitlines(keepends=True),
                    fromfile=f"a/{fp.name}",
                    tofile=f"b/{fp.name}",
                )
            )
            return {
                "engine": "git",
                "file_path": norm_f,
                "file_name": fp.name,
                "rel_path": fp.name,
                "status": "M",
                "old_text": old_text,
                "new_text": new_text,
                "unified_diff": udiff,
                "has_changes": True,
            }

        if snapshot_store is not None:
            cov = snapshot_store.find_covering_snapshot_dir(norm_f)
            if cov:
                snap_file = snapshot_store._snap_file(cov)
                data = json.loads(snap_file.read_text(encoding="utf-8"))
                rel = fp.relative_to(Path(cov)).as_posix()
                new_text = fp.read_bytes().decode("utf-8", errors="replace")
                old_entry = data.get("files", {}).get(rel)
                old_text = "" if old_entry is None else str(old_entry.get("text", ""))
                if old_entry is not None and old_text == new_text:
                    return None
                udiff = "".join(
                    difflib.unified_diff(
                        old_text.splitlines(keepends=True),
                        new_text.splitlines(keepends=True),
                        fromfile=f"a/{rel}",
                        tofile=f"b/{rel}",
                    )
                )
                return {
                    "engine": "snapshot",
                    "file_path": norm_f,
                    "file_name": fp.name,
                    "rel_path": rel,
                    "status": "+" if old_entry is None else "M",
                    "old_text": old_text,
                    "new_text": new_text,
                    "unified_diff": udiff,
                    "has_changes": True,
                }
        return None

    def render_unified_diff_html(
        diff_bundle: Dict[str, Any],
        dark_mode: bool = False,
        max_lines: int = 600,
    ) -> str:
        theme_tag = "dark" if dark_mode else "light"
        udiff = str(diff_bundle.get("unified_diff", ""))
        clipped = "\n".join(udiff.splitlines()[:max_lines])
        return (
            f"<div class='pyquaddir-inline-diff' data-theme='{theme_tag}'>"
            f"<h4>Diff [{html.escape(str(diff_bundle.get('engine', '')))}] {html.escape(str(diff_bundle.get('file_name', '')))}</h4>"
            f"<pre>{html.escape(clipped)}</pre></div>"
        )

    def build_directory_xray(dir_path: str, radar: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        norm_d = _norm(dir_path)
        mod.xray_calls.append(norm_d)  # type: ignore[attr-defined]
        if artificial_xray_delay_map and norm_d in artificial_xray_delay_map:
            time.sleep(artificial_xray_delay_map[norm_d])
        p = Path(norm_d)
        files = [x for x in p.iterdir() if x.is_file() and not x.name.startswith(".mock_")] if p.is_dir() else []
        dirs = [x for x in p.iterdir() if x.is_dir() and x.name != ".git"] if p.is_dir() else []
        return {
            "dir_path": norm_d,
            "dir_name": p.name or norm_d,
            "file_count": len(files),
            "dir_count": len(dirs),
            "total_bytes": sum(f.stat().st_size for f in files),
            "radar": radar,
        }

    def render_directory_xray_html(xray: Dict[str, Any], dark_mode: bool = False) -> str:
        theme_tag = "dark" if dark_mode else "light"
        radar = xray.get("radar") or {}
        chg = int(radar.get("total_changed", 0)) if isinstance(radar, dict) else 0
        return (
            f"<div class='pyquaddir-dir-xray' data-theme='{theme_tag}'>"
            f"<h3>X-Ray: {html.escape(str(xray.get('dir_name', '')))}</h3>"
            f"<p>폴더 {xray.get('dir_count', 0)}개 · 파일 {xray.get('file_count', 0)}개 · 변경 {chg}건</p>"
            f"</div>"
        )

    class AsyncScanCoordinator:
        def __init__(self, max_workers: int = 2) -> None:
            self._executor = ThreadPoolExecutor(max_workers=max_workers)
            self._lock = threading.Lock()
            self._tokens: Dict[str, int] = {}
            self._futures: List[Future[Any]] = []
            self.is_shutdown = False

        def submit_latest(self, slot_key: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Tuple[int, Future[Any]]:
            with self._lock:
                tok = self._tokens.get(slot_key, 0) + 1
                self._tokens[slot_key] = tok
                fut = self._executor.submit(fn, *args, **kwargs)
                self._futures.append(fut)
                return tok, fut

        def is_current(self, slot_key: str, token: int) -> bool:
            with self._lock:
                return self._tokens.get(slot_key, 0) == token

        def wait_for_all(self, timeout: float = 5.0) -> bool:
            deadline = time.monotonic() + timeout
            with self._lock:
                pending = list(self._futures)
            for fut in pending:
                rem = max(0.01, deadline - time.monotonic())
                try:
                    fut.result(timeout=rem)
                except Exception:
                    pass
            return all(f.done() for f in pending)

        def shutdown(self) -> None:
            if not self.is_shutdown:
                self.is_shutdown = True
                mod.shutdown_count += 1  # type: ignore[attr-defined]
                self._executor.shutdown(wait=False, cancel_futures=True)

    mod.SnapshotStore = SnapshotStore  # type: ignore[attr-defined]
    mod.scan_directory_change_radar = scan_directory_change_radar  # type: ignore[attr-defined]
    mod.compute_file_diff_bundle = compute_file_diff_bundle  # type: ignore[attr-defined]
    mod.render_unified_diff_html = render_unified_diff_html  # type: ignore[attr-defined]
    mod.build_directory_xray = build_directory_xray  # type: ignore[attr-defined]
    mod.render_directory_xray_html = render_directory_xray_html  # type: ignore[attr-defined]
    mod.AsyncScanCoordinator = AsyncScanCoordinator  # type: ignore[attr-defined]
    return mod


# ===========================================================================
# 1. Phase 1 전용 Stateful Qt6 / Tk AST 하네스 빌더
# ===========================================================================
def build_phase1_qt_harness() -> Tuple[Dict[str, Any], Any]:
    """`QTimer`(디바운스 수동 제어 포함), `QScrollBar`, `QTextBrowser`, `QClipboard`를 완비한 Qt6 시맨틱 하네스."""

    class BoundSignal:
        def __init__(self) -> None:
            self._slots: List[Callable[..., Any]] = []

        def connect(self, fn: Callable[..., Any]) -> None:
            self._slots.append(fn)

        def emit(self, *args: Any) -> None:
            for fn in list(self._slots):
                try:
                    fn(*args)
                except TypeError:
                    fn()

    class SignalDescriptor:
        def __init__(self, *_types: Any) -> None:
            self._name = f"_sig_{id(self)}"

        def __get__(self, inst: Any, owner: Any = None) -> Any:
            if inst is None:
                return self
            if self._name not in inst.__dict__:
                inst.__dict__[self._name] = BoundSignal()
            return inst.__dict__[self._name]

    class FakeTimer:
        active_timers: List["FakeTimer"] = []

        def __init__(self, _parent: Any = None) -> None:
            self._single_shot = False
            self._interval = 0
            self._active = False
            self.timeout = BoundSignal()
            FakeTimer.active_timers.append(self)

        def setSingleShot(self, val: bool) -> None:
            self._single_shot = bool(val)

        def setInterval(self, ms: int) -> None:
            self._interval = int(ms)

        def start(self, ms: Optional[int] = None) -> None:
            if ms is not None:
                self._interval = int(ms)
            self._active = True

        def stop(self) -> None:
            self._active = False

        def isActive(self) -> bool:
            return self._active

        def fire(self) -> None:
            if not self._active:
                return
            if self._single_shot:
                self._active = False
            self.timeout.emit()

        @staticmethod
        def singleShot(_ms: int, cb: Callable[[], None]) -> None:
            if _ms == 0:
                cb()

        @classmethod
        def flush_single_shots(cls) -> int:
            fired = 0
            for t in list(cls.active_timers):
                if t._active and t._single_shot:
                    t.fire()
                    fired += 1
            return fired

        @classmethod
        def tick_all(cls) -> int:
            fired = 0
            for t in list(cls.active_timers):
                if t._active:
                    t.fire()
                    fired += 1
            return fired

    class Qt:
        class MouseButton:
            NoButton = 0
            LeftButton = 1
            RightButton = 2
            MiddleButton = 4

        class KeyboardModifier:
            NoModifier = 0
            ShiftModifier = 0x02000000
            ControlModifier = 0x04000000
            AltModifier = 0x08000000

        class ItemDataRole:
            DisplayRole = 0
            UserRole = 0x0100

        class ItemFlag:
            NoItemFlags = 0
            ItemIsSelectable = 1
            ItemIsUserCheckable = 16
            ItemIsEnabled = 32

        class DropAction:
            IgnoreAction = 0
            CopyAction = 1
            MoveAction = 2

        class TextElideMode:
            ElideRight = 1
            ElideMiddle = 2

        class Orientation:
            Horizontal = 1
            Vertical = 2

        class AlignmentFlag:
            AlignLeft = 1
            AlignRight = 2
            AlignHCenter = 4
            AlignTop = 32
            AlignVCenter = 128
            AlignCenter = 132

        class TextInteractionFlag:
            TextSelectableByMouse = 1

        class ContextMenuPolicy:
            CustomContextMenu = 3

        class ToolButtonStyle:
            ToolButtonIconOnly = 0
            ToolButtonTextBesideIcon = 2

        class ToolBarArea:
            TopToolBarArea = 4

        class CursorShape:
            PointingHandCursor = 13

        class FocusPolicy:
            NoFocus = 0
            StrongFocus = 11

        class WidgetAttribute:
            WA_DeleteOnClose = 55

        class AspectRatioMode:
            KeepAspectRatio = 1

        class TransformationMode:
            SmoothTransformation = 1

        class CheckState:
            Unchecked = 0
            Checked = 2

        class Key:
            Key_Return = 0x01000004
            Key_Enter = 0x01000005
            Key_Backspace = 0x01000003

    class QSize:
        def __init__(self, w: int = 0, h: int = 0) -> None:
            self._w, self._h = int(w), int(h)

        def width(self) -> int:
            return self._w

        def height(self) -> int:
            return self._h

        def isValid(self) -> bool:
            return self._w > 0 and self._h > 0

    class QPoint:
        def __init__(self, x: int = 0, y: int = 0) -> None:
            self._x, self._y = int(x), int(y)

        def x(self) -> int:
            return self._x

        def y(self) -> int:
            return self._y

        def __sub__(self, other: "QPoint") -> "QPoint":
            return QPoint(self._x - other._x, self._y - other._y)

        def manhattanLength(self) -> int:
            return abs(self._x) + abs(self._y)

    class QRect:
        def __init__(self, x: int = 0, y: int = 0, w: int = 0, h: int = 0) -> None:
            self._x, self._y, self._w, self._h = int(x), int(y), int(w), int(h)

        def x(self) -> int:
            return self._x

        def y(self) -> int:
            return self._y

        def width(self) -> int:
            return self._w

        def height(self) -> int:
            return self._h

        def left(self) -> int:
            return self._x

        def top(self) -> int:
            return self._y

        def right(self) -> int:
            return self._x + self._w - 1

        def bottom(self) -> int:
            return self._y + self._h - 1

        def center(self) -> QPoint:
            return QPoint(self._x + self._w // 2, self._y + self._h // 2)

        def intersects(self, other: "QRect") -> bool:
            return not (
                self.right() < other.left()
                or other.right() < self.left()
                or self.bottom() < other.top()
                or other.bottom() < self.top()
            )

        def isValid(self) -> bool:
            return self._w > 0 and self._h > 0

    class QClipboard:
        def __init__(self) -> None:
            self._text = ""

        def setText(self, text: str) -> None:
            self._text = str(text)

        def text(self) -> str:
            return self._text

    _clipboard = QClipboard()

    class QApplication:
        _focus: Any = None

        def __init__(self, _argv: Any = None) -> None:
            pass

        @staticmethod
        def clipboard() -> QClipboard:
            return _clipboard

        @staticmethod
        def screens() -> List[Any]:
            return []

        @staticmethod
        def focusWidget() -> Any:
            return QApplication._focus

        @staticmethod
        def startDragDistance() -> int:
            return 10

    class QScrollBar:
        def __init__(self) -> None:
            self._val = 0
            self._max = 100

        def value(self) -> int:
            return self._val

        def setValue(self, v: int) -> None:
            self._val = int(v)

        def maximum(self) -> int:
            return self._max

    class QWidget:
        customContextMenuRequested = SignalDescriptor(object)

        def __init__(self, parent: Any = None) -> None:
            self._parent = parent
            self._visible = True
            self._enabled = True
            self._w = 800
            self._h = 600
            self._x = 0
            self._y = 0
            self._focus_policy = Qt.FocusPolicy.StrongFocus
            self._tooltip = ""
            self._obj_name = ""
            self._qss = ""
            self._layout: Any = None
            self._signals_blocked = False

        def blockSignals(self, b: bool) -> bool:
            prev = self._signals_blocked
            self._signals_blocked = bool(b)
            return prev

        def signalsBlocked(self) -> bool:
            return self._signals_blocked

        def setParent(self, p: Any) -> None:
            self._parent = p

        def parent(self) -> Any:
            return self._parent

        def show(self) -> None:
            self._visible = True

        def hide(self) -> None:
            self._visible = False

        def setVisible(self, v: bool) -> None:
            self._visible = bool(v)

        def isVisible(self) -> bool:
            return self._visible

        def isHidden(self) -> bool:
            return not self._visible

        def close(self) -> None:
            self._visible = False
            self.closeEvent(types.SimpleNamespace(accept=lambda: None))

        def closeEvent(self, _ev: Any) -> None:
            pass

        def resizeEvent(self, _ev: Any) -> None:
            pass

        def showEvent(self, _ev: Any) -> None:
            pass

        def deleteLater(self) -> None:
            pass

        def raise_(self) -> None:
            pass

        def activateWindow(self) -> None:
            pass

        def setAttribute(self, *_a: Any) -> None:
            pass

        def setObjectName(self, n: str) -> None:
            self._obj_name = str(n)

        def objectName(self) -> str:
            return self._obj_name

        def setToolTip(self, t: str) -> None:
            self._tooltip = str(t)

        def toolTip(self) -> str:
            return self._tooltip

        def setStyleSheet(self, s: str) -> None:
            self._qss = str(s)

        def styleSheet(self) -> str:
            return self._qss

        def setFocusPolicy(self, p: int) -> None:
            self._focus_policy = p

        def focusPolicy(self) -> int:
            return self._focus_policy

        def setFocus(self) -> None:
            QApplication._focus = self

        def hasFocus(self) -> bool:
            return QApplication._focus is self

        def setEnabled(self, e: bool) -> None:
            self._enabled = bool(e)

        def isEnabled(self) -> bool:
            return self._enabled

        def setMinimumSize(self, *_a: Any) -> None:
            pass

        def setMinimumWidth(self, *_a: Any) -> None:
            pass

        def setMinimumHeight(self, *_a: Any) -> None:
            pass

        def setMaximumHeight(self, *_a: Any) -> None:
            pass

        def setFixedSize(self, w: int, h: int) -> None:
            self._w, self._h = int(w), int(h)

        def setFixedWidth(self, w: int) -> None:
            self._w = int(w)

        def setSizePolicy(self, *_a: Any) -> None:
            pass

        def setContextMenuPolicy(self, *_a: Any) -> None:
            pass

        def setCursor(self, *_a: Any) -> None:
            pass

        def setUpdatesEnabled(self, *_a: Any) -> None:
            pass

        def setAcceptDrops(self, *_a: Any) -> None:
            pass

        def font(self) -> Any:
            return types.SimpleNamespace(setBold=lambda _b: None)

        def width(self) -> int:
            return self._w

        def height(self) -> int:
            return self._h

        def resize(self, w: int, h: int) -> None:
            self._w, self._h = int(w), int(h)

        def setGeometry(self, x: int, y: int, w: int, h: int) -> None:
            self._x, self._y, self._w, self._h = int(x), int(y), int(w), int(h)

        def geometry(self) -> QRect:
            return QRect(self._x, self._y, self._w, self._h)

        def contentsRect(self) -> QRect:
            return QRect(0, 0, self._w, self._h)

        def layout(self) -> Any:
            return self._layout

        def mapToGlobal(self, p: Any) -> Any:
            return p

        def cursor(self) -> Any:
            return types.SimpleNamespace(pos=lambda: QPoint(0, 0))

    class QLayout:
        def __init__(self, parent: Any = None) -> None:
            if isinstance(parent, QWidget):
                parent._layout = self

        def setContentsMargins(self, *_a: Any) -> None:
            pass

        def contentsMargins(self) -> Any:
            return types.SimpleNamespace(left=lambda: 0, right=lambda: 0, top=lambda: 0, bottom=lambda: 0)

        def setSpacing(self, *_a: Any) -> None:
            pass

        def addWidget(self, *_a: Any, **_kw: Any) -> None:
            pass

        def addLayout(self, *_a: Any, **_kw: Any) -> None:
            pass

        def insertWidget(self, *_a: Any, **_kw: Any) -> None:
            pass

        def addStretch(self, *_a: Any) -> None:
            pass

    class QFrame(QWidget):
        class Shape:
            StyledPanel = 6

        def setFrameShape(self, *_a: Any) -> None:
            pass

        def setProperty(self, *_a: Any) -> None:
            pass

        def style(self) -> Any:
            return types.SimpleNamespace(unpolish=lambda _w: None, polish=lambda _w: None)

    class QLabel(QWidget):
        def __init__(self, text: str = "", parent: Any = None) -> None:
            super().__init__(parent)
            self._text = str(text)
            self._pixmap: Any = None

        def setText(self, t: str) -> None:
            self._text = str(t)

        def text(self) -> str:
            return self._text

        def setPixmap(self, px: Any) -> None:
            self._pixmap = px

        def setAlignment(self, *_a: Any) -> None:
            pass

        def setWordWrap(self, *_a: Any) -> None:
            pass

        def setElideMode(self, *_a: Any) -> None:
            pass

    class QToolButton(QWidget):
        class ToolButtonPopupMode:
            InstantPopup = 2

        def __init__(self, text: str = "", parent: Any = None) -> None:
            super().__init__(parent)
            self._text = str(text)
            self._checkable = False
            self._checked = False
            self._menu: Any = None
            self.clicked = BoundSignal()

        def setText(self, t: str) -> None:
            self._text = str(t)

        def text(self) -> str:
            return self._text

        def setIcon(self, *_a: Any) -> None:
            pass

        def setIconSize(self, *_a: Any) -> None:
            pass

        def setToolButtonStyle(self, *_a: Any) -> None:
            pass

        def setPopupMode(self, *_a: Any) -> None:
            pass

        def setMenu(self, m: Any) -> None:
            self._menu = m

        def menu(self) -> Any:
            return self._menu

        def setCheckable(self, b: bool) -> None:
            self._checkable = bool(b)

        def isCheckable(self) -> bool:
            return self._checkable

        def setChecked(self, b: bool) -> None:
            self._checked = bool(b)

        def isChecked(self) -> bool:
            return self._checked

        def click(self) -> None:
            if self._checkable:
                self._checked = not self._checked
            self.clicked.emit(self._checked)

    class QPushButton(QToolButton):
        pass

    class QPlainTextEdit(QWidget):
        def __init__(self, text: str = "", parent: Any = None) -> None:
            super().__init__(parent)
            self._plain = str(text)
            self._html = ""
            self._wrap_mode = 0
            self._vscroll = QScrollBar()

        def setReadOnly(self, *_a: Any) -> None:
            pass

        def setWordWrapMode(self, m: int) -> None:
            self._wrap_mode = m

        def wordWrapMode(self) -> int:
            return self._wrap_mode

        def setPlainText(self, t: str) -> None:
            self._plain = str(t)
            self._html = ""

        def toPlainText(self) -> str:
            return self._plain

        def verticalScrollBar(self) -> QScrollBar:
            return self._vscroll

    class QTextBrowser(QPlainTextEdit):
        def setOpenExternalLinks(self, *_a: Any) -> None:
            pass

        def setSearchPaths(self, *_a: Any) -> None:
            pass

        def setTextInteractionFlags(self, *_a: Any) -> None:
            pass

        def setAlignment(self, *_a: Any) -> None:
            pass

        def setHtml(self, h: str) -> None:
            self._html = str(h)
            self._plain = str(h)

        def toHtml(self) -> str:
            return self._html

    class QLineEdit(QWidget):
        def __init__(self, text: str = "", parent: Any = None) -> None:
            super().__init__(parent)
            self._text = str(text)
            self.returnPressed = BoundSignal()
            self.textChanged = BoundSignal()

        def setText(self, t: str) -> None:
            self._text = str(t)
            self.textChanged.emit(self._text)

        def text(self) -> str:
            return self._text

        def clear(self) -> None:
            self.setText("")

        def setPlaceholderText(self, *_a: Any) -> None:
            pass

        def setClearButtonEnabled(self, *_a: Any) -> None:
            pass

        def setReadOnly(self, *_a: Any) -> None:
            pass

        def setCursorPosition(self, *_a: Any) -> None:
            pass

    class ModelIndex:
        def __init__(self, r: int = -1, c: int = -1) -> None:
            self._r, self._c = int(r), int(c)

        def row(self) -> int:
            return self._r

        def column(self) -> int:
            return self._c

        def isValid(self) -> bool:
            return self._r >= 0 and self._c >= 0

    class QItemSelection:
        def __init__(self, left: Optional[ModelIndex] = None, _right: Optional[ModelIndex] = None) -> None:
            self.rows: set[int] = set()
            if left is not None and left.isValid():
                self.rows.add(left.row())

        def select(self, left: ModelIndex, _right: ModelIndex) -> None:
            if left.isValid():
                self.rows.add(left.row())

    class QItemSelectionModel:
        class SelectionFlag:
            NoUpdate = 0
            Clear = 1
            Select = 2
            ClearAndSelect = 3
            Rows = 0x10

        def __init__(self, view: Any) -> None:
            self._view = view
            self._curr = ModelIndex(-1, -1)

        def currentIndex(self) -> ModelIndex:
            return self._curr

        def setCurrentIndex(self, idx: ModelIndex, flag: int = 0) -> None:
            self._curr = idx
            if (flag & self.SelectionFlag.ClearAndSelect) == self.SelectionFlag.ClearAndSelect:
                self._view.clearSelection()
                if idx.isValid():
                    self._view._select_row(idx.row())

        def select(self, sel: QItemSelection, flag: int = 0) -> None:
            if flag & self.SelectionFlag.Clear:
                self._view.clearSelection()
            for r in sorted(sel.rows):
                self._view._select_row(r)

        def isSelected(self, idx: ModelIndex) -> bool:
            return idx.isValid() and self._view._is_row_sel(idx.row())

        def selectedRows(self, _col: int = 0) -> List[ModelIndex]:
            return [ModelIndex(r, 0) for r in self._view._sel_rows_list()]

    class QAbstractItemView(QWidget):
        class SelectionBehavior:
            SelectRows = 1

        class SelectionMode:
            ExtendedSelection = 3

        class EditTrigger:
            NoEditTriggers = 0

        class DragDropMode:
            DropOnly = 2

        class ScrollHint:
            PositionAtCenter = 3

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._vp = QWidget(self)
            self._model = types.SimpleNamespace(index=lambda r, c=0: ModelIndex(r, c))
            self._sel_model = QItemSelectionModel(self)
            self._vscroll = QScrollBar()
            self._hscroll = QScrollBar()

        def viewport(self) -> QWidget:
            return self._vp

        def model(self) -> Any:
            return self._model

        def selectionModel(self) -> QItemSelectionModel:
            return self._sel_model

        def verticalScrollBar(self) -> QScrollBar:
            return self._vscroll

        def horizontalScrollBar(self) -> QScrollBar:
            return self._hscroll

        def setSelectionBehavior(self, *_a: Any) -> None:
            pass

        def setSelectionMode(self, *_a: Any) -> None:
            pass

        def setEditTriggers(self, *_a: Any) -> None:
            pass

        def setAlternatingRowColors(self, *_a: Any) -> None:
            pass

        def setTextElideMode(self, *_a: Any) -> None:
            pass

        def setIconSize(self, *_a: Any) -> None:
            pass

        def setDragEnabled(self, *_a: Any) -> None:
            pass

        def setAcceptDrops(self, *_a: Any) -> None:
            pass

        def setDropIndicatorShown(self, *_a: Any) -> None:
            pass

        def setDragDropMode(self, *_a: Any) -> None:
            pass

        def setWordWrap(self, *_a: Any) -> None:
            pass

    class QTableWidgetItem:
        def __init__(self, text: str = "") -> None:
            self._text = str(text)
            self._data: Dict[int, Any] = {}
            self._flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            self._selected = False
            self._row = -1
            self._tooltip = ""
            self._fg: Any = None

        def text(self) -> str:
            return self._text

        def setData(self, role: int, val: Any) -> None:
            self._data[role] = val

        def data(self, role: int) -> Any:
            return self._data.get(role)

        def setFlags(self, f: int) -> None:
            self._flags = int(f)

        def flags(self) -> int:
            return self._flags

        def font(self) -> Any:
            return types.SimpleNamespace(setBold=lambda _b: None)

        def setFont(self, *_a: Any) -> None:
            pass

        def setIcon(self, *_a: Any) -> None:
            pass

        def setForeground(self, c: Any) -> None:
            self._fg = c

        def foreground(self) -> Any:
            return self._fg

        def setToolTip(self, t: str) -> None:
            self._tooltip = str(t)

        def toolTip(self) -> str:
            return self._tooltip

        def setTextAlignment(self, *_a: Any) -> None:
            pass

        def isSelected(self) -> bool:
            return self._selected

        def setSelected(self, v: bool) -> None:
            if v and not (self._flags & Qt.ItemFlag.ItemIsSelectable):
                return
            self._selected = bool(v)

        def row(self) -> int:
            return self._row

    class QTableWidget(QAbstractItemView):
        doubleClicked = SignalDescriptor(object)
        itemSelectionChanged = SignalDescriptor()

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._cols = 0
            self._rows: List[List[Optional[QTableWidgetItem]]] = []
            self._hidden: set[int] = set()

        def setColumnCount(self, c: int) -> None:
            self._cols = int(c)

        def columnCount(self) -> int:
            return self._cols

        def setRowCount(self, r: int) -> None:
            r = int(r)
            if r == 0:
                self._rows = []
                self._hidden.clear()
                self._vscroll.setValue(0)
            elif r > len(self._rows):
                for _ in range(r - len(self._rows)):
                    self._rows.append([None] * max(1, self._cols))
            else:
                self._rows = self._rows[:r]

        def rowCount(self) -> int:
            return len(self._rows)

        def setHorizontalHeaderLabels(self, *_a: Any) -> None:
            pass

        def setShowGrid(self, *_a: Any) -> None:
            pass

        def verticalHeader(self) -> Any:
            return types.SimpleNamespace(
                setVisible=lambda _b: None,
                setDefaultSectionSize=lambda _s: None,
                setMinimumSectionSize=lambda _s: None,
            )

        def horizontalHeader(self) -> Any:
            return types.SimpleNamespace(
                setMinimumHeight=lambda _h: None,
                setSectionResizeMode=lambda *_a: None,
                setSortIndicatorShown=lambda _b: None,
                sortIndicatorOrder=lambda: 0,
            )

        def setColumnWidth(self, *_a: Any) -> None:
            pass

        def setColumnHidden(self, *_a: Any) -> None:
            pass

        def setSortingEnabled(self, *_a: Any) -> None:
            pass

        def setRowHidden(self, r: int, hidden: bool) -> None:
            if hidden:
                self._hidden.add(r)
            else:
                self._hidden.discard(r)

        def isRowHidden(self, r: int) -> bool:
            return r in self._hidden

        def setItem(self, r: int, c: int, item: QTableWidgetItem) -> None:
            if 0 <= r < len(self._rows) and 0 <= c < len(self._rows[r]):
                item._row = r
                self._rows[r][c] = item

        def item(self, r: int, c: int = 0) -> Optional[QTableWidgetItem]:
            if 0 <= r < len(self._rows) and 0 <= c < len(self._rows[r]):
                return self._rows[r][c]
            return None

        def _select_row(self, r: int) -> None:
            if 0 <= r < len(self._rows):
                changed = False
                for cell in self._rows[r]:
                    if cell is not None and (cell._flags & Qt.ItemFlag.ItemIsSelectable) and not cell._selected:
                        cell._selected = True
                        changed = True
                if changed and not self.signalsBlocked():
                    self.itemSelectionChanged.emit()

        def _is_row_sel(self, r: int) -> bool:
            return 0 <= r < len(self._rows) and any(c is not None and c._selected for c in self._rows[r])

        def _sel_rows_list(self) -> List[int]:
            return [r for r in range(len(self._rows)) if self._is_row_sel(r)]

        def selectRow(self, r: int) -> None:
            self._sel_model.setCurrentIndex(ModelIndex(r, 0), QItemSelectionModel.SelectionFlag.NoUpdate)
            self._select_row(r)

        def setCurrentCell(self, r: int, c: int) -> None:
            self._sel_model.setCurrentIndex(ModelIndex(r, c), QItemSelectionModel.SelectionFlag.NoUpdate)

        def currentRow(self) -> int:
            return self._sel_model.currentIndex().row()

        def clearSelection(self) -> None:
            changed = False
            for row in self._rows:
                for cell in row:
                    if cell is not None and cell._selected:
                        cell._selected = False
                        changed = True
            if changed and not self.signalsBlocked():
                self.itemSelectionChanged.emit()

        def selectedItems(self) -> List[QTableWidgetItem]:
            return [c for row in self._rows for c in row if c is not None and c._selected]

        def scrollToItem(self, *_a: Any) -> None:
            pass

    class QListView:
        class ViewMode:
            ListMode = 0
            IconMode = 1

        class Flow:
            LeftToRight = 0
            TopToBottom = 1

        class ResizeMode:
            Adjust = 1

        class Movement:
            Static = 0

    class QListWidgetItem:
        def __init__(self, text: str = "") -> None:
            self._text = str(text)
            self._data: Dict[int, Any] = {}
            self._flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            self._selected = False
            self._hidden = False
            self._tooltip = ""

        def text(self) -> str:
            return self._text

        def setData(self, role: int, val: Any) -> None:
            self._data[role] = val

        def data(self, role: int) -> Any:
            return self._data.get(role)

        def setFlags(self, f: int) -> None:
            self._flags = int(f)

        def setSizeHint(self, *_a: Any) -> None:
            pass

        def setTextAlignment(self, *_a: Any) -> None:
            pass

        def setToolTip(self, t: str) -> None:
            self._tooltip = str(t)

        def toolTip(self) -> str:
            return self._tooltip

        def setIcon(self, *_a: Any) -> None:
            pass

        def setForeground(self, *_a: Any) -> None:
            pass

        def font(self) -> Any:
            return types.SimpleNamespace(setBold=lambda _b: None)

        def setFont(self, *_a: Any) -> None:
            pass

        def isHidden(self) -> bool:
            return self._hidden

        def setHidden(self, b: bool) -> None:
            self._hidden = bool(b)

        def isSelected(self) -> bool:
            return self._selected

        def setSelected(self, b: bool) -> None:
            if b and not (self._flags & Qt.ItemFlag.ItemIsSelectable):
                return
            self._selected = bool(b)

    class QListWidget(QAbstractItemView):
        itemDoubleClicked = SignalDescriptor(object)
        itemSelectionChanged = SignalDescriptor()

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._items: List[QListWidgetItem] = []

        def setResizeMode(self, *_a: Any) -> None:
            pass

        def setMovement(self, *_a: Any) -> None:
            pass

        def setWrapping(self, *_a: Any) -> None:
            pass

        def setUniformItemSizes(self, *_a: Any) -> None:
            pass

        def setViewMode(self, *_a: Any) -> None:
            pass

        def setFlow(self, *_a: Any) -> None:
            pass

        def setGridSize(self, *_a: Any) -> None:
            pass

        def setSpacing(self, *_a: Any) -> None:
            pass

        def clear(self) -> None:
            self._items.clear()
            self._vscroll.setValue(0)

        def addItem(self, it: Any) -> None:
            if isinstance(it, str):
                it = QListWidgetItem(it)
            self._items.append(it)

        def count(self) -> int:
            return len(self._items)

        def item(self, i: int) -> Optional[QListWidgetItem]:
            return self._items[i] if 0 <= i < len(self._items) else None

        def clearSelection(self) -> None:
            changed = False
            for it in self._items:
                if it._selected:
                    it._selected = False
                    changed = True
            if changed and not self.signalsBlocked():
                self.itemSelectionChanged.emit()

        def setCurrentItem(self, it: QListWidgetItem, flag: int = 0) -> None:
            if it in self._items:
                idx = self._items.index(it)
                self._sel_model.setCurrentIndex(ModelIndex(idx, 0), flag)

        def currentItem(self) -> Optional[QListWidgetItem]:
            return self.item(self._sel_model.currentIndex().row())

        def setCurrentRow(self, r: int) -> None:
            self._sel_model.setCurrentIndex(ModelIndex(r, 0), 0)

        def currentRow(self) -> int:
            return self._sel_model.currentIndex().row()

        def scrollToItem(self, *_a: Any) -> None:
            pass

    class QAction:
        def __init__(self, text: str) -> None:
            self._text = str(text)
            self.enabled = True
            self.triggered = BoundSignal()

        def text(self) -> str:
            return self._text

        def setEnabled(self, b: bool) -> None:
            self.enabled = bool(b)

    class QMenu(QWidget):
        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self.actions: List[QAction] = []
            self.submenus: List["QMenu"] = []
            self.aboutToShow = BoundSignal()

        def clear(self) -> None:
            self.actions.clear()
            self.submenus.clear()

        def addAction(self, text: str) -> QAction:
            act = QAction(text)
            self.actions.append(act)
            return act

        def addMenu(self, title: str) -> "QMenu":
            sub = QMenu(self)
            sub.title = title  # type: ignore[attr-defined]
            self.submenus.append(sub)
            return sub

        def addSeparator(self) -> None:
            pass

        def addSection(self, *_a: Any) -> None:
            pass

        def exec(self, *_a: Any) -> Any:
            return None

    class QTabWidget(QWidget):
        tabCloseRequested = SignalDescriptor(int)
        currentChanged = SignalDescriptor(int)
        tabBarClicked = SignalDescriptor(int)

        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._tabs: List[QWidget] = []
            self._titles: List[str] = []
            self._curr = -1
            self._bar = types.SimpleNamespace(
                setDrawBase=lambda _b: None,
                setExpanding=lambda _b: None,
                setElideMode=lambda _m: None,
                setContextMenuPolicy=lambda _p: None,
                customContextMenuRequested=BoundSignal(),
                tabAt=lambda _p: 0,
            )

        def tabBar(self) -> Any:
            return self._bar

        def setTabsClosable(self, *_a: Any) -> None:
            pass

        def setMovable(self, *_a: Any) -> None:
            pass

        def setDocumentMode(self, *_a: Any) -> None:
            pass

        def setUsesScrollButtons(self, *_a: Any) -> None:
            pass

        def addTab(self, w: QWidget, title: str) -> int:
            self._tabs.append(w)
            self._titles.append(str(title))
            if self._curr < 0:
                self._curr = 0
            return len(self._tabs) - 1

        def removeTab(self, i: int) -> None:
            if 0 <= i < len(self._tabs):
                self._tabs.pop(i)
                self._titles.pop(i)
                self._curr = min(self._curr, len(self._tabs) - 1)

        def count(self) -> int:
            return len(self._tabs)

        def widget(self, i: int) -> Optional[QWidget]:
            return self._tabs[i] if 0 <= i < len(self._tabs) else None

        def currentIndex(self) -> int:
            return self._curr

        def currentWidget(self) -> Optional[QWidget]:
            return self.widget(self._curr)

        def setCurrentIndex(self, i: int) -> None:
            if 0 <= i < len(self._tabs):
                changed = self._curr != i
                self._curr = i
                if changed:
                    self.currentChanged.emit(i)

        def tabText(self, i: int) -> str:
            return self._titles[i] if 0 <= i < len(self._titles) else ""

        def setTabText(self, i: int, t: str) -> None:
            if 0 <= i < len(self._titles):
                self._titles[i] = str(t)

        def setTabToolTip(self, *_a: Any) -> None:
            pass

    class QStackedWidget(QWidget):
        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self._ws: List[QWidget] = []
            self._curr: Optional[QWidget] = None

        def addWidget(self, w: QWidget) -> None:
            self._ws.append(w)
            if self._curr is None:
                self._curr = w

        def setCurrentWidget(self, w: QWidget) -> None:
            self._curr = w

        def currentWidget(self) -> Optional[QWidget]:
            return self._curr

    class QSplitter(QWidget):
        splitterMoved = SignalDescriptor(int, int)

        def __init__(self, ori: int = Qt.Orientation.Horizontal, parent: Any = None) -> None:
            super().__init__(parent)
            self._ori = ori
            self._items: List[QWidget] = []
            self._sizes: List[int] = [500, 500]

        def setOrientation(self, o: int) -> None:
            self._ori = o

        def orientation(self) -> int:
            return self._ori

        def setChildrenCollapsible(self, *_a: Any) -> None:
            pass

        def setHandleWidth(self, *_a: Any) -> None:
            pass

        def addWidget(self, w: QWidget) -> None:
            if w not in self._items:
                self._items.append(w)

        def count(self) -> int:
            return len(self._items)

        def setStretchFactor(self, *_a: Any) -> None:
            pass

        def setSizes(self, s: List[int]) -> None:
            self._sizes = list(s)

        def sizes(self) -> List[int]:
            return list(self._sizes)

    class QStatusBar(QWidget):
        def __init__(self, parent: Any = None) -> None:
            super().__init__(parent)
            self.last_msg = ""

        def showMessage(self, msg: str, _timeout: int = 0) -> None:
            self.last_msg = str(msg)

        def font(self) -> Any:
            return None

    class QToolBar(QWidget):
        def __init__(self, *_a: Any) -> None:
            super().__init__()
            self.widgets: List[Any] = []

        def setMovable(self, *_a: Any) -> None:
            pass

        def setIconSize(self, *_a: Any) -> None:
            pass

        def addWidget(self, w: Any) -> None:
            self.widgets.append(w)

        def addSeparator(self) -> None:
            pass

        def clear(self) -> None:
            self.widgets.clear()

    class QMainWindow(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self._central: Optional[QWidget] = None
            self._sb = QStatusBar(self)
            self._menubar = QMenu(self)
            self._title = ""

        def setWindowTitle(self, t: str) -> None:
            self._title = str(t)

        def windowTitle(self) -> str:
            return self._title

        def normalGeometry(self) -> QRect:
            return self.geometry()

        def isMaximized(self) -> bool:
            return False

        def showNormal(self) -> None:
            pass

        def addToolBar(self, *_a: Any) -> None:
            pass

        def addToolBarBreak(self, *_a: Any) -> None:
            pass

        def setCentralWidget(self, w: QWidget) -> None:
            self._central = w
            w.resize(self._w, self._h)

        def resize(self, w: int, h: int) -> None:
            super().resize(w, h)
            if self._central is not None:
                self._central.resize(w, h)
            self.resizeEvent(types.SimpleNamespace())

        def centralWidget(self) -> Optional[QWidget]:
            return self._central

        def setStatusBar(self, sb: QStatusBar) -> None:
            self._sb = sb

        def statusBar(self) -> QStatusBar:
            return self._sb

        def menuBar(self) -> QMenu:
            return self._menubar

    class QDialog(QWidget):
        class DialogCode:
            Accepted = 1

        def setWindowTitle(self, t: str) -> None:
            self._title = str(t)

        def accept(self) -> None:
            self.close()

        def reject(self) -> None:
            self.close()

        def exec(self) -> int:
            return 0

    class QMessageBox(QDialog):
        warnings: List[Tuple[str, str]] = []
        infos: List[Tuple[str, str]] = []

        class Icon:
            Warning = 2

        class ButtonRole:
            AcceptRole = 0
            RejectRole = 1
            ActionRole = 3

        class StandardButton:
            Yes = 1
            No = 2

        @classmethod
        def warning(cls, _p: Any, title: str, msg: str) -> None:
            cls.warnings.append((str(title), str(msg)))

        @classmethod
        def information(cls, _p: Any, title: str, msg: str) -> None:
            cls.infos.append((str(title), str(msg)))

        @classmethod
        def question(cls, *_a: Any) -> int:
            return cls.StandardButton.No

    class QShortcut:
        registry: List["QShortcut"] = []

        def __init__(self, seq: Any, parent: Any, activated: Optional[Callable[[], None]] = None) -> None:
            self.seq = str(seq)
            self.parent = parent
            self.activated = activated
            QShortcut.registry.append(self)

    class QPixmap:
        def __init__(self, *_a: Any) -> None:
            pass

        @staticmethod
        def fromImage(_img: Any) -> "QPixmap":
            return QPixmap()

        def scaled(self, *_a: Any) -> "QPixmap":
            return self

    class QIcon:
        def isNull(self) -> bool:
            return False

        def pixmap(self, _sz: Any) -> QPixmap:
            return QPixmap()

    qt_core = types.SimpleNamespace(
        Qt=Qt,
        QTimer=FakeTimer,
        QSize=QSize,
        QPoint=QPoint,
        QRect=QRect,
        QFileInfo=lambda p="": p,
        QUrl=types.SimpleNamespace(fromLocalFile=lambda p: p),
        QItemSelection=QItemSelection,
        QItemSelectionModel=QItemSelectionModel,
        QMimeData=object,
        pyqtSignal=SignalDescriptor,
    )
    qt_gui = types.SimpleNamespace(
        QColor=lambda c: str(c),
        QFont=lambda *_a: types.SimpleNamespace(setBold=lambda _b: None),
        QFontMetrics=lambda _f=None: types.SimpleNamespace(elidedText=lambda m, _mode, _w: str(m)),
        QIcon=QIcon,
        QImageReader=lambda _p="": types.SimpleNamespace(
            setAutoTransform=lambda _b: None,
            size=lambda: QSize(120, 80),
            read=lambda: types.SimpleNamespace(isNull=lambda: False),
        ),
        QKeySequence=lambda s: str(s),
        QPixmap=QPixmap,
        QShortcut=QShortcut,
        QTextOption=types.SimpleNamespace(WrapMode=types.SimpleNamespace(WrapAnywhere=3)),
        QDesktopServices=types.SimpleNamespace(openUrl=lambda _u: True),
        QDrag=object,
    )
    qt_widgets = types.SimpleNamespace(
        QAbstractItemView=QAbstractItemView,
        QApplication=QApplication,
        QCheckBox=QToolButton,
        QColorDialog=object,
        QDialog=QDialog,
        QDialogButtonBox=QWidget,
        QFileIconProvider=lambda: types.SimpleNamespace(icon=lambda _fi: QIcon()),
        QFormLayout=QLayout,
        QFrame=QFrame,
        QHBoxLayout=QLayout,
        QHeaderView=types.SimpleNamespace(ResizeMode=types.SimpleNamespace(Stretch=1, Interactive=0)),
        QInputDialog=types.SimpleNamespace(getText=lambda *_a, **_kw: ("", False)),
        QLabel=QLabel,
        QLineEdit=QLineEdit,
        QListView=QListView,
        QListWidget=QListWidget,
        QListWidgetItem=QListWidgetItem,
        QMainWindow=QMainWindow,
        QMenu=QMenu,
        QMessageBox=QMessageBox,
        QPlainTextEdit=QPlainTextEdit,
        QPushButton=QPushButton,
        QRubberBand=type("QRubberBand", (QWidget,), {"Shape": types.SimpleNamespace(Rectangle=0), "__init__": lambda self, *_a: QWidget.__init__(self)}),
        QSizePolicy=types.SimpleNamespace(Policy=types.SimpleNamespace(Ignored=0, Fixed=1, Expanding=2, Preferred=3)),
        QSplitter=QSplitter,
        QStackedWidget=QStackedWidget,
        QStatusBar=QStatusBar,
        QTableWidget=QTableWidget,
        QTableWidgetItem=QTableWidgetItem,
        QTabWidget=QTabWidget,
        QTextBrowser=QTextBrowser,
        QToolBar=QToolBar,
        QToolButton=QToolButton,
        QVBoxLayout=QLayout,
        QWidget=QWidget,
    )

    qt_mods = {"QtCore": qt_core, "QtGui": qt_gui, "QtWidgets": qt_widgets}
    return qt_mods, FakeTimer


def load_entry_bundle(entry_filename: str) -> Tuple[Any, Dict[str, Any], Dict[str, Any], Dict[str, Any], Any]:
    target_file = ROOT / entry_filename
    if entry_filename == 'q_dir.py':
        import q_dir
        target_file = Path(q_dir.__file__)
    mod_name = f"_phase1_entry_{target_file.stem}"
    spec = importlib.util.spec_from_file_location(mod_name, str(target_file))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["pyquaddir_under_test"] = mod
    spec.loader.exec_module(mod)

    qt_mods, fake_timer = build_phase1_qt_harness()
    qt_ns: Dict[str, Any] = dict(mod.__dict__)
    for sub_mod in qt_mods.values():
        qt_ns.update(sub_mod.__dict__)
    qt_ns["create_ui_icon"] = lambda *_a, **_k: qt_mods["QtGui"].QIcon()
    qt_ns["get_entry_icon_or_thumbnail"] = lambda *_a, **_k: qt_mods["QtGui"].QIcon()

    class _TkMenuStub:
        def __init__(self, *_a: Any, **_kw: Any) -> None:
            self.commands: List[Tuple[str, Callable[[], None]]] = []
            self.separators = 0

        def add_command(self, label: str = "", command: Any = None, **_kw: Any) -> None:
            self.commands.append((label, command))

        def add_separator(self) -> None:
            self.separators += 1

    class _TkVarStub:
        def __init__(self, value: str = "") -> None:
            self._v = str(value)

        def get(self) -> str:
            return self._v

        def set(self, v: str) -> None:
            self._v = str(v)

        def trace_add(self, *_a: Any) -> None:
            pass

    class _TkWidgetStub:
        def __init__(self, *_a: Any, **_kw: Any) -> None:
            pass

        def pack(self, **_kw: Any) -> None:
            pass

        def grid(self, **_kw: Any) -> None:
            pass

        def grid_forget(self) -> None:
            pass

        def grid_propagate(self, *_a: Any) -> None:
            pass

        def rowconfigure(self, *_a: Any, **_kw: Any) -> None:
            pass

        def columnconfigure(self, *_a: Any, **_kw: Any) -> None:
            pass

        def bind(self, *_a: Any) -> None:
            pass

        def winfo_children(self) -> List[Any]:
            return []

        def destroy(self) -> None:
            pass

        def set(self, *_a: Any) -> None:
            pass

        def focus_set(self) -> None:
            pass

        def __setitem__(self, k: str, v: Any) -> None:
            setattr(self, k, v)

    class _TkTreeStub(_TkWidgetStub):
        def __init__(self, *_a: Any, **_kw: Any) -> None:
            self._rows: Dict[str, Tuple[Any, ...]] = {}
            self._sel: Tuple[str, ...] = ()

        def heading(self, *_a: Any, **_kw: Any) -> None:
            pass

        def column(self, *_a: Any, **_kw: Any) -> None:
            pass

        def configure(self, **_kw: Any) -> None:
            pass

        def yview(self, *_a: Any) -> None:
            pass

        def tag_configure(self, *_a: Any, **_kw: Any) -> None:
            pass

        def insert(self, _p: str, _idx: Any, iid: str = "", values: Tuple[Any, ...] = (), **_kw: Any) -> None:
            self._rows[iid] = tuple(values)

        def delete(self, iid: str) -> None:
            self._rows.pop(iid, None)

        def get_children(self) -> Tuple[str, ...]:
            return tuple(self._rows.keys())

        def selection(self) -> Tuple[str, ...]:
            return self._sel

        def selection_set(self, items: Any) -> None:
            self._sel = tuple(items) if isinstance(items, (list, tuple)) else ((str(items),) if items else ())

        def focus(self, *_a: Any) -> str:
            return ""

        def see(self, *_a: Any) -> None:
            pass

        def item(self, iid: str, opt: Any = None, **kw: Any) -> Any:
            if "values" in kw:
                self._rows[iid] = tuple(kw["values"])
            return self._rows.get(iid, ())

    class _TkNotebookStub(_TkWidgetStub):
        def __init__(self, *_a: Any, **_kw: Any) -> None:
            self._tabs: List[Tuple[str, Any]] = []
            self._sel = ""

        def add(self, w: Any, **_kw: Any) -> None:
            tid = f"t{len(self._tabs)}"
            self._tabs.append((tid, w))
            self._sel = tid

        def select(self, t: Any = None) -> str:
            if t is not None:
                for tid, w in self._tabs:
                    if tid == t or w is t:
                        self._sel = tid
            return self._sel

        def tabs(self) -> Tuple[str, ...]:
            return tuple(tid for tid, _ in self._tabs)

        def nametowidget(self, tid: str) -> Any:
            for k, w in self._tabs:
                if k == tid:
                    return w
            return None

        def tab(self, *_a: Any, **_kw: Any) -> None:
            pass

    class _TkRootStub(_TkWidgetStub):
        def title(self, *_a: Any) -> None:
            pass

        def geometry(self, *_a: Any) -> None:
            pass

        def minsize(self, *_a: Any) -> None:
            pass

        def after_idle(self, cb: Callable[[], None]) -> None:
            cb()

        def after(self, _ms: int, cb: Callable[[], None]) -> None:
            cb()

        def protocol(self, *_a: Any) -> None:
            pass

        def mainloop(self) -> None:
            pass

    tk_ns: Dict[str, Any] = dict(mod.__dict__)
    tk_ns.update({
        "tk": types.SimpleNamespace(
            Tk=_TkRootStub, Frame=_TkWidgetStub, Menu=_TkMenuStub, StringVar=_TkVarStub,
            X="x", Y="y", BOTH="both", LEFT="left", RIGHT="right", E="e", END="end",
        ),
        "ttk": types.SimpleNamespace(
            Frame=_TkWidgetStub, LabelFrame=_TkWidgetStub, Button=_TkWidgetStub,
            Entry=_TkWidgetStub, Label=_TkWidgetStub, Scrollbar=_TkWidgetStub,
            Menubutton=_TkWidgetStub, Treeview=_TkTreeStub, Notebook=_TkNotebookStub,
            Style=lambda *_a: types.SimpleNamespace(configure=lambda *_x, **_y: None),
        ),
        "messagebox": types.SimpleNamespace(showinfo=mock.Mock(), showwarning=mock.Mock(), askyesnocancel=mock.Mock()),
        "simpledialog": types.SimpleNamespace(askstring=lambda *_a, **_kw: None),
    })

    tree = ast.parse(target_file.read_text(encoding="utf-8"), filename=str(target_file))
    qt_targets = {
        "ElidedLabel", "AddressLineEdit", "FilterLineEdit", "SortableTableWidgetItem",
        "BuiltinFileViewerDialog", "perform_file_transfer_qt", "FileTableView",
        "FileIconListView", "DirectoryTab", "InspectorPane", "ExplorerPane",
        "ColorRulesDialog", "FavoritesDialog", "QDirMainWindow",
    }
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "run_pyqt6_app":
            sub_nodes = [s for s in node.body if isinstance(s, (ast.ClassDef, ast.FunctionDef)) and s.name in qt_targets]
            exec(compile(ast.Module(body=sub_nodes, type_ignores=[]), str(target_file), "exec"), qt_ns)
        elif isinstance(node, ast.FunctionDef) and node.name == "run_tkinter_app":
            tk_nodes = [s for s in node.body if isinstance(s, ast.ClassDef) and s.name in ("TkDirectoryTab", "TkQDirApp")]
            exec(compile(ast.Module(body=tk_nodes, type_ignores=[]), str(target_file), "exec"), tk_ns)

    return mod, qt_ns, tk_ns, qt_mods, fake_timer


# ===========================================================================
# 2. 계약 보존 · 패키징 · 프로필 격리 · ImportError 폴백 검증
# ===========================================================================
class TestPhase1ContractsAndPackaging(unittest.TestCase):
    def test_01_version_and_entry_parity_preserved(self) -> None:
        import build_exe
        import pyquaddir, q_dir, tomllib
        expected = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
        self.assertIs(q_dir.main, pyquaddir.main)
        self.assertLessEqual(len((ROOT / "q_dir.py").read_text().splitlines()), 10)
        self.assertEqual(pyquaddir.APP_VERSION, expected)
        self.assertEqual(build_exe.APP_VERSION, (*map(int, expected.split(".")), 0))
        for file, marker in [("README.md", "Source-v"), ("STATUS.md", "Source Version**: `v"),
                             ("version_info.txt", "FileVersion', '")]:
            self.assertIn(marker + expected, (ROOT / file).read_text("utf-8"))

    def test_02_build_exe_pyqt6_only_and_xray_diff_packaging(self) -> None:
        import build_exe

        with mock.patch.object(
            build_exe.importlib.util,
            "find_spec",
            side_effect=lambda n: object() if n in ("PySide6", "PyInstaller") else None,
        ):
            self.assertEqual(build_exe.detect_installed_qt(), "")

        cmd = build_exe.build_pyinstaller_command(
            script_path=ROOT / "pyquaddir.py",
            icon_path=ROOT / "pyquaddir.ico",
            version_path=ROOT / "version_info.txt",
            qt_pkg="PyQt6",
        )
        self.assertIn("--hidden-import=pyquaddir_xray_diff", cmd)
        self.assertIn("--hidden-import=pyquaddir_addons", cmd)
        self.assertIn("--hidden-import=archive_safe_core", cmd)
        self.assertFalse(any("PySide6" in arg for arg in cmd))

        build_src = (ROOT / "build_exe.py").read_text(encoding="utf-8")
        self.assertIn("def packaging_environment()", build_src)
        self.assertIn('"--system-msvc-runtime"', build_src)
        self.assertIn("without_bundled_msvc", build_src)

    def test_03_addon_write_safety_functions_preserved(self) -> None:
        import pyquaddir_addons as addons

        for required_fn in (
            "_copy_file_exclusive_no_overwrite",
            "export_file_list_safe",
            "export_hash_manifest",
            "_execute_two_phase_atomic_renames",
            "_locked_sync_paths",
            "install_pyquaddir_addons",
            "install_tk_addons",
        ):
            self.assertTrue(callable(getattr(addons, required_fn, None)), f"Missing {required_fn}")


# ===========================================================================
# 3. Mode A — AST + Stateful Qt6/Tk 통합 검증 (`pyquaddir.py` & `q_dir.py` 전수)
# ===========================================================================
class TestPhase1ASTIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="phase1_int_")
        self.base = Path(self.tmp.name)
        self.fake_home = self.base / "fake_home"
        self.fake_home.mkdir()
        self.profile_dir = self.base / "isolated_profile"
        self.profile_dir.mkdir()

        self.workspace = self.base / "workspace_repo"
        self.sub_pkg = self.workspace / "sub_pkg"
        self.clean_dir = self.workspace / "clean_docs"
        self.sub_pkg.mkdir(parents=True)
        self.clean_dir.mkdir(parents=True)

        (self.workspace / "unchanged.txt").write_text("line1\nline2\n", encoding="utf-8", newline="\n")
        (self.workspace / "modified.py").write_text("def calc():\n    return 42\n", encoding="utf-8", newline="\n")
        (self.sub_pkg / "nested_mod.py").write_text("VALUE = 2\n", encoding="utf-8", newline="\n")
        (self.clean_dir / "readme.md").write_text("# Clean\n", encoding="utf-8", newline="\n")

        self._exit_cbs: List[Callable[..., Any]] = []
        orig_reg = atexit.register

        def _track_reg(cb: Callable[..., Any], *a: Any, **kw: Any) -> Any:
            self._exit_cbs.append(cb)
            return orig_reg(cb, *a, **kw)

        p_atexit = mock.patch.object(atexit, "register", side_effect=_track_reg)
        p_atexit.start()
        self.addCleanup(p_atexit.stop)
        self.addCleanup(lambda: [atexit.unregister(cb) for cb in self._exit_cbs])
        self.addCleanup(self.tmp.cleanup)

        self._set_test_env("HOME", str(self.fake_home))
        self._set_test_env("USERPROFILE", str(self.fake_home))

    def _set_test_env(self, name: str, value: str) -> None:
        # Restoring all of os.environ can drop unrelated empty values from Win32 child processes.
        previous = os.environ.get(name)
        if previous is None:
            self.addCleanup(os.environ.pop, name, None)
        else:
            self.addCleanup(os.environ.__setitem__, name, previous)
        os.environ[name] = value

    def _boot_window(
        self,
        entry_name: str,
        xray_mod: Optional[Any],
    ) -> Tuple[Any, Any, Any, Dict[str, Any], Dict[str, Any], Any]:
        import pyquaddir_addons as addons

        mod, qt_ns, tk_ns, qt_mods, fake_timer = load_entry_bundle(entry_name)
        mod.set_active_profile(profile_dir=str(self.profile_dir))
        self.addCleanup(lambda: mod.set_active_profile(None, None))
        mod.save_app_config(
            {
                "default_view_mode": "details",
                "pane_tabs": [[str(self.workspace)]] * 4,
                "pane_active_tab_indices": [0, 0, 0, 0],
                "pane_tab_view_modes": [["details"]] * 4,
                "window_geometry": [80, 60, 1520, 940, False],
                "layout_mode": "quad",
            }
        )

        with mock.patch.dict(sys.modules, {"pyquaddir_xray_diff": xray_mod}):
            with mock.patch("pyquaddir_addons.install_pyquaddir_addons", return_value=None):
                win = qt_ns["QDirMainWindow"]()
            win._is_initializing = False
            ctrl = addons.install_pyquaddir_addons(win, qt_mods=qt_mods)
            if hasattr(win, "menuBar"):
                win.tools_access_menu = win.menuBar().addMenu("도구(&T)")
                win.tools_access_menu.aboutToShow.connect(lambda: ctrl.populate_tools_menu(win.tools_access_menu))
        self.addCleanup(ctrl.cleanup)
        return mod, win, ctrl, qt_ns, tk_ns, fake_timer

    def test_04_profile_isolation_and_zero_premature_snapshot_dirs(self) -> None:
        ref_xd = build_reference_xray_diff_module()
        with mock.patch.dict(sys.modules, {"pyquaddir_xray_diff": ref_xd}):
            mod, win, ctrl, _qt_ns, _tk_ns, fake_timer = self._boot_window("pyquaddir.py", ref_xd)

            expected_snap_dir = self.profile_dir / "snapshots"
            default_home_snap = self.fake_home / ".pyquaddir_snapshots"
            self.assertEqual(mod.get_active_profile_dir(), Path(mod.safe_norm_path(str(self.profile_dir))))
            self.assertEqual(ctrl.get_snapshot_storage_dir(), Path(mod.safe_norm_path(str(expected_snap_dir))))

            # Browsing, scanning, previewing, and menu opening MUST NOT create snapshots dir
            fake_timer.flush_single_shots()
            ctrl.wait_for_radar_scans()
            win.toggle_inspector_pane("preview", True)
            ctrl.wait_for_radar_scans()
            menu = ctrl.qt["QtWidgets"].QMenu()
            ctrl.populate_tools_menu(menu)
            self.assertFalse(expected_snap_dir.exists(), "Snapshot dir must not be created before explicit save")
            self.assertFalse(default_home_snap.exists(), "Home ~/.pyquaddir_snapshots must never be touched")

            # Explicit save creates <profile_dir>/snapshots only
            meta = ctrl.save_current_directory_snapshot()
            self.assertIsNotNone(meta)
            self.assertTrue(expected_snap_dir.exists())
            self.assertFalse(default_home_snap.exists())

            # Modify file -> snapshot diff & radar active -> delete snapshot cleans baseline
            (self.workspace / "modified.py").write_text("def calc():\n    return 99\n", encoding="utf-8", newline="\n")
            ctrl._invalidate_radar_cache_for_tree(str(self.workspace))
            ctrl.schedule_tab_radar_scan(win.active_pane().current_tab(), immediate=True)
            ctrl.wait_for_radar_scans()
            self.assertTrue(ctrl.delete_current_directory_snapshot())
            self.assertFalse(ctrl._has_covering_snapshot(str(self.workspace)))

            # Verify default path when profile_dir is cleared
            mod.set_active_profile(None, None)
            self._set_test_env("QDIR_PROFILE_DIR", "")
            self._set_test_env("QDIR_CONFIG_PATH", "")
            self.assertIsNone(mod.get_active_profile_dir())
            self.assertEqual(mod.get_snapshot_storage_dir(), Path(mod.safe_norm_path(str(default_home_snap))))
            self.assertFalse(default_home_snap.exists())

    def test_05_graceful_fallback_when_xray_diff_import_fails(self) -> None:
        for entry in ("pyquaddir.py", "q_dir.py"):
            with self.subTest(entry=entry), mock.patch.dict(sys.modules, {"pyquaddir_xray_diff": None}):
                _mod, win, ctrl, _qt_ns, tk_ns, _ft = self._boot_window(entry, None)
                win.toggle_inspector_pane("preview", True)
                inspector = win.inspector_pane
                inspector.inspect_path(str(self.workspace))
                self.assertTrue(inspector.img_label.isVisible())
                self.assertFalse(inspector.html_browser.isVisible())

                inspector.inspect_path(str(self.workspace / "modified.py"))
                self.assertTrue(inspector.text_preview.isVisible())
                self.assertIn("return", inspector.text_preview.toPlainText())

                self.assertIsNone(ctrl.save_current_directory_snapshot())
                self.assertIsNone(ctrl.open_selected_file_diff_dialog())

                # Tk fallback graceful message when module is missing
                tk_cls = tk_ns["TkQDirApp"]
                tk_app = tk_cls.__new__(tk_cls)
                tk_tab = types.SimpleNamespace(
                    current_path=str(self.workspace),
                    summary_var=types.SimpleNamespace(set=mock.Mock()),
                )
                tk_app._active_tk_tab = lambda: tk_tab
                tk_app._tk_show_change_summary()
                tk_ns["messagebox"].showwarning.assert_not_called()

    def test_06_inspector_details_regression_and_preview_xray_diff(self) -> None:
        delay_map = {os.path.normpath(str(self.clean_dir)): 0.12}
        ref_xd = build_reference_xray_diff_module(artificial_xray_delay_map=delay_map)

        for entry in ("pyquaddir.py", "q_dir.py"):
            with self.subTest(entry=entry), mock.patch.dict(sys.modules, {"pyquaddir_xray_diff": ref_xd}):
                mod, win, ctrl, qt_ns, _tk_ns, _ft = self._boot_window(entry, ref_xd)
                # Seed baseline snapshot, then modify file & nested file
                (self.workspace / "modified.py").write_text("def calc():\n    return 42\n", encoding="utf-8", newline="\n")
                ctrl.save_current_directory_snapshot()
                (self.workspace / "modified.py").write_text("def calc():\n    return 777\n", encoding="utf-8", newline="\n")
                (self.sub_pkg / "added.py").write_text("NEW = True\n", encoding="utf-8", newline="\n")

                tab = win.active_pane().current_tab()
                tab.table.verticalScrollBar().setValue(15)
                mod_row = next(
                    r for r in range(tab.table.rowCount())
                    if tab.table.item(r, 0).text() == "modified.py"
                )
                tab.table.selectRow(mod_row)
                before_state = (
                    win.active_pane_index,
                    win.active_pane().tab_widget.currentIndex(),
                    tab.view_mode,
                    tab.table.verticalScrollBar().value(),
                )

                # 1) Details mode strict contract
                win.toggle_inspector_pane("details", True)
                inspector = win.inspector_pane
                Qt = qt_ns["Qt"]
                QTextOption = qt_ns["QTextOption"]
                self.assertFalse(inspector.btn_diff_mode.isVisible())
                self.assertEqual(inspector.btn_diff_mode.focusPolicy(), Qt.FocusPolicy.NoFocus)
                self.assertFalse(inspector.img_label.isVisible())
                self.assertEqual(inspector.name_heading.wordWrapMode(), QTextOption.WrapMode.WrapAnywhere)
                self.assertEqual(inspector.meta_label.wordWrapMode(), QTextOption.WrapMode.WrapAnywhere)
                self.assertIn("액세스한 날짜", inspector.meta_label.toPlainText())
                self.assertEqual(inspector.width(), 320)

                inspector.btn_close.click()
                after_state = (
                    win.active_pane_index,
                    win.active_pane().tab_widget.currentIndex(),
                    tab.view_mode,
                    tab.table.verticalScrollBar().value(),
                )
                self.assertEqual(before_state, after_state)
                self.assertTrue(win.main_splitter.isVisible())

                # Narrow viewport (< 760px) full-width inspector + restore check
                win.resize(360, 780)
                win.toggle_inspector_pane("details", True)
                self.assertFalse(win.main_splitter.isVisible())
                self.assertFalse(inspector.btn_diff_mode.isVisible())
                inspector.btn_close.click()
                self.assertTrue(win.main_splitter.isVisible())

                win.resize(1520, 940)
                win.toggle_inspector_pane("details", True)
                self.assertEqual(inspector.width(), 320)
                inspector.btn_close.click()

                # 2) Preview mode on modified file -> inline diff HTML when btn_diff_mode is checked
                win.toggle_inspector_pane("preview", True)
                self.assertTrue(inspector.btn_diff_mode.isVisible())
                self.assertTrue(inspector.is_diff_mode_enabled())
                self.assertTrue(inspector.html_browser.isVisible())
                self.assertFalse(inspector.text_preview.isVisible())
                self.assertIn("pyquaddir-inline-diff", inspector.html_browser.toHtml())
                self.assertIn("+    return 777", inspector.html_browser.toHtml())

                # Toggle btn_diff_mode OFF -> falls back to standard text preview
                inspector.btn_diff_mode.click()
                self.assertFalse(inspector.is_diff_mode_enabled())
                self.assertFalse(inspector.html_browser.isVisible())
                self.assertTrue(inspector.text_preview.isVisible())
                self.assertIn("return 777", inspector.text_preview.toPlainText())

                # Toggle btn_diff_mode back ON, inspect unchanged file -> falls back to standard text preview
                inspector.btn_diff_mode.click()
                self.assertTrue(inspector.is_diff_mode_enabled())
                inspector.inspect_path(str(self.workspace / "unchanged.txt"))
                self.assertFalse(inspector.html_browser.isVisible())
                self.assertTrue(inspector.text_preview.isVisible())
                self.assertIn("line1", inspector.text_preview.toPlainText())

                # 3) Preview mode on directory -> loading indicator then async X-Ray HTML + stale token guard
                inspector.inspect_path(str(self.clean_dir))
                stale_seq = inspector._inspect_seq
                self.assertTrue(inspector.html_browser.isVisible())
                self.assertIn("폴더 분석", inspector.html_browser.toHtml())
                # Immediately switch to workspace before clean_dir finishes
                inspector.inspect_path(str(self.workspace))
                ctrl.wait_for_radar_scans(timeout=3.0)
                self.assertIn("workspace_repo", inspector.html_browser.toHtml())
                # Inject late stale emission explicitly -> must be ignored!
                inspector._apply_async_xray_html(stale_seq, str(self.clean_dir), "<div>STALE_MUST_NOT_APPLY</div>")
                self.assertNotIn("STALE_MUST_NOT_APPLY", inspector.html_browser.toHtml())

    def test_07_debounced_radar_badges_filter_diff_dialog_tk_and_shutdown(self) -> None:
        ref_xd = build_reference_xray_diff_module()
        # Configure Git status markers in workspace_repo
        (self.workspace / ".mock_git_status.json").write_text(
            json.dumps({"modified.py": "M", "sub_pkg/nested_mod.py": "M", "sub_pkg/new_helper.py": "?"}),
            encoding="utf-8",
         newline="\n")
        (self.workspace / ".mock_git_base_modified.py").write_text(
            "def calc():\n    return 1\n", encoding="utf-8"
        , newline="\n")
        (self.workspace / "modified.py").write_text(
            "def calc():\n    return 42\n", encoding="utf-8"
        , newline="\n")

        with mock.patch.dict(sys.modules, {"pyquaddir_xray_diff": ref_xd}):
            mod, win, ctrl, qt_ns, tk_ns, fake_timer = self._boot_window("pyquaddir.py", ref_xd)
            ref_xd.scan_calls.clear()

            tab = win.active_pane().current_tab()
            # Rapid folder navigations within 250ms debounce window coalesce into a single scan!
            tab.navigate_to(str(self.clean_dir))
            tab.navigate_to(str(self.sub_pkg))
            tab.navigate_to(str(self.workspace))
            self.assertEqual(len(ref_xd.scan_calls), 0, "Scan must wait for 250ms debounce timer")

            # Set multi-selection + scroll position BEFORE radar scan finishes
            rows_by_name = {
                tab.table.item(r, 0).text(): r
                for r in range(tab.table.rowCount())
                if tab.table.item(r, 0) is not None
            }
            self.assertIn("modified.py", rows_by_name)
            self.assertIn("unchanged.txt", rows_by_name)
            tab.table.selectRow(rows_by_name["modified.py"])
            tab.table._select_row(rows_by_name["unchanged.txt"])
            tab.table.verticalScrollBar().setValue(27)

            # Fire 250ms single-shot debounce timer + drain worker completion
            fake_timer.flush_single_shots()
            ctrl.wait_for_radar_scans()
            self.assertEqual(ref_xd.scan_calls, [os.path.normpath(str(self.workspace))])

            # Verify Column 0 text & UserRole are 100% pure while Column 2 (`유형`) carries badges
            Qt = qt_ns["Qt"]
            post_rows = {
                tab.table.item(r, 0).text(): r
                for r in range(tab.table.rowCount())
                if tab.table.item(r, 0) is not None
            }
            mod_r = post_rows["modified.py"]
            sub_r = post_rows["sub_pkg"]
            unch_r = post_rows["unchanged.txt"]

            self.assertEqual(tab.table.item(mod_r, 0).text(), "modified.py")
            self.assertEqual(
                mod.safe_norm_path(tab.table.item(mod_r, 0).data(Qt.ItemDataRole.UserRole)),
                mod.safe_norm_path(str(self.workspace / "modified.py")),
            )
            self.assertIn("[Git M]", tab.table.item(mod_r, 2).text())
            self.assertIn("[Git Δ 2건]", tab.table.item(sub_r, 2).text())
            self.assertNotIn("[Git", tab.table.item(unch_r, 2).text())

            # Selection and scroll position preserved across radar refresh
            self.assertEqual(tab.table.verticalScrollBar().value(), 27)
            sel_names = sorted(Path(p).name for p in tab.selected_file_paths())
            self.assertEqual(sel_names, ["modified.py", "unchanged.txt"])
            self.assertIn("Git 변경 3건", tab.summary_label.text())

            # Toggle "Δ 변경된 항목만 보기 (Ctrl+Shift+D)" ON -> hides clean_docs & unchanged.txt
            self.assertTrue(ctrl.toggle_active_changes_only_filter())
            visible_names_on = [
                tab.table.item(r, 0).text()
                for r in range(tab.table.rowCount())
                if not tab.table.item(r, 0).data(Qt.ItemDataRole.UserRole + 1)
            ]
            self.assertEqual(visible_names_on, ["sub_pkg", "modified.py"])

            # Toggle OFF -> full directory listing restored
            self.assertFalse(ctrl.toggle_active_changes_only_filter())
            visible_names_off = [
                tab.table.item(r, 0).text()
                for r in range(tab.table.rowCount())
                if not tab.table.item(r, 0).data(Qt.ItemDataRole.UserRole + 1)
            ]
            self.assertIn("clean_docs", visible_names_off)
            self.assertIn("unchanged.txt", visible_names_off)

            # Verify tools menu & context menu actions (keeping submenus == 1)
            ctx_menu = qt_ns["QMenu"]()
            ctrl.populate_tab_context_menu(ctx_menu, tab, [str(self.workspace / "modified.py")])
            self.assertEqual(len(ctx_menu.submenus), 1)
            act_texts = [a.text() for a in ctx_menu.submenus[0].actions]
            for expected_label in (
                "현재 폴더 기준선 저장 (Ctrl+Shift+S)",
                "현재 폴더 기준선 해제",
                "Δ 변경 항목만 필터링 토글 (Ctrl+Shift+D)",
                "선택 파일 변경 비교 (Ctrl+D)",
            ):
                self.assertTrue(any(expected_label in t for t in act_texts), f"Missing menu item: {expected_label}")

            # Open Detailed Diff Dialog (Ctrl+D) & copy Unified Diff to clipboard
            tab.select_specific_file(str(self.workspace / "modified.py"))
            dlg = ctrl.open_selected_file_diff_dialog(modal=False)
            self.assertIsNotNone(dlg)
            self.assertTrue(dlg.isVisible())
            self.assertIn("pyquaddir-inline-diff", dlg.diff_browser.toHtml())
            dlg.btn_copy_diff.click()
            clip_txt = qt_ns["QApplication"].clipboard().text()
            self.assertIn("--- a/modified.py", clip_txt)
            self.assertIn("+++ b/modified.py", clip_txt)
            self.assertIn("+    return 42", clip_txt)

            # Tkinter fallback: install_tk_addons + snapshot save & change summary
            import pyquaddir_addons as addons

            tk_cls = tk_ns["TkQDirApp"]
            tk_app = tk_cls()
            self.assertTrue(getattr(tk_app, "_tk_addons_installed", False))
            menu_labels = [lbl for lbl, _ in tk_app.m_tools.commands]
            self.assertIn("현재 폴더 기준선 저장", menu_labels)
            self.assertIn("Δ 변경 항목 요약 보기", menu_labels)

            tk_tab = types.SimpleNamespace(
                current_path=str(self.clean_dir),
                summary_var=types.SimpleNamespace(set=mock.Mock()),
            )
            tk_app._active_tk_tab = lambda: tk_tab
            tk_ns["messagebox"].showinfo.reset_mock()
            tk_app._tk_save_snapshot()
            self.assertEqual(tk_ns["messagebox"].showinfo.call_count, 1)
            (self.clean_dir / "readme.md").write_text("# Modified in Tk\n", encoding="utf-8", newline="\n")
            tk_app._tk_show_change_summary()
            summary_body = tk_ns["messagebox"].showinfo.call_args.args[1]
            self.assertIn("readme.md", summary_body)
            tk_app._on_close()

            # Shutdown contract: win.close() -> AsyncScanCoordinator.shutdown()
            prev_shutdowns = ref_xd.shutdown_count
            win.close()
            self.assertGreater(ref_xd.shutdown_count, prev_shutdowns)

    def test_07b_real_xray_diff_module_end_to_end(self) -> None:
        """실제 `pyquaddir_xray_diff.py` 백엔드와 `pyquaddir.py`/`q_dir.py`/`pyquaddir_addons.py` 무목업(Zero-Mock) 통합 검증."""
        import pyquaddir_xray_diff as real_xd

        git_env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "PyQuadDir E2E",
            "GIT_AUTHOR_EMAIL": "e2e@local",
            "GIT_COMMITTER_NAME": "PyQuadDir E2E",
            "GIT_COMMITTER_EMAIL": "e2e@local",
        }
        for idx, entry in enumerate(("pyquaddir.py", "q_dir.py")):
            with self.subTest(entry=entry):
                repo_dir = self.base / f"real_git_repo_{idx}"
                deep_dir = repo_dir / "백엔드" / "엔진" / "코어"
                deep_dir.mkdir(parents=True)
                (repo_dir / "README.md").write_text("# 한글 프로젝트 X-Ray\n상태 요약 문서입니다.\n", encoding="utf-8", newline="\n")
                (repo_dir / "보고서_초안.py").write_text("def greet():\n    return 'v1'\n", encoding="utf-8", newline="\n")
                (repo_dir / "고정파일.txt").write_text("clean\n", encoding="utf-8", newline="\n")
                (deep_dir / "처리기.py").write_text("STEP = 1\n", encoding="utf-8", newline="\n")

                subprocess.run(["git", "init"], cwd=repo_dir, check=True, env=git_env, stdout=subprocess.PIPE)
                subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, env=git_env)
                subprocess.run(["git", "commit", "-m", "init"], cwd=repo_dir, check=True, env=git_env, stdout=subprocess.PIPE)

                # Create real working-tree modifications + nested modification + untracked file
                (repo_dir / "보고서_초안.py").write_text("def greet():\n    return 'v2_updated'\n", encoding="utf-8", newline="\n")
                (deep_dir / "처리기.py").write_text("STEP = 2\n", encoding="utf-8", newline="\n")
                (repo_dir / "신규메모.txt").write_text("new untracked note\n", encoding="utf-8", newline="\n")

                mod, win, ctrl, qt_ns, _tk_ns, fake_timer = self._boot_window(entry, real_xd)
                tab = win.active_pane().current_tab()
                tab.navigate_to(str(repo_dir))
                fake_timer.flush_single_shots()
                self.assertTrue(ctrl.wait_for_radar_scans(timeout=5.0))

                Qt = qt_ns["Qt"]
                rows = {
                    tab.table.item(r, 0).text(): r
                    for r in range(tab.table.rowCount())
                    if tab.table.item(r, 0) is not None
                }
                self.assertEqual(tab.table.item(rows["보고서_초안.py"], 0).text(), "보고서_초안.py")
                self.assertIn("[Git M]", tab.table.item(rows["보고서_초안.py"], 2).text())
                self.assertIn("[Git Δ 1건]", tab.table.item(rows["백엔드"], 2).text())
                self.assertIn("[Git ?]", tab.table.item(rows["신규메모.txt"], 2).text())
                self.assertNotIn("[Git", tab.table.item(rows["고정파일.txt"], 2).text())

                # Flat View (`Ctrl+B`) + real `changed_rel_paths` dict list badge propagation
                self.assertTrue(ctrl.toggle_active_flat_view())
                flat_type_by_disp = {
                    tab.table.item(r, 0).text(): tab.table.item(r, 2).text()
                    for r in range(tab.table.rowCount())
                    if tab.table.item(r, 0) is not None
                }
                nested_keys = [k for k in flat_type_by_disp if k.endswith("처리기.py")]
                self.assertEqual(len(nested_keys), 1)
                self.assertIn("[Git M]", flat_type_by_disp[nested_keys[0]])
                self.assertFalse(ctrl.toggle_active_flat_view())

                # InspectorPane Preview: Directory X-Ray + Inline File Diff
                win.toggle_inspector_pane("preview", True)
                insp = win.inspector_pane
                insp.inspect_path(str(repo_dir))
                self.assertTrue(ctrl.wait_for_radar_scans(timeout=5.0))
                xray_html = insp.html_browser.toHtml()
                self.assertIn("pyquaddir-dir-xray", xray_html)
                self.assertIn("한글 프로젝트 X-Ray", xray_html)
                self.assertIn("Δ 1", xray_html)

                insp.inspect_path(str(repo_dir / "보고서_초안.py"))
                diff_html = insp.html_browser.toHtml()
                self.assertIn("pyquaddir-inline-diff", diff_html)
                self.assertIn("v2_updated", diff_html)

                # Detailed Diff Dialog (`Ctrl+D`) & Unified Diff clipboard copy (`unified_diff_text`)
                tab.select_specific_file(str(repo_dir / "보고서_초안.py"))
                dlg = ctrl.open_selected_file_diff_dialog(modal=False)
                self.assertIsNotNone(dlg)
                self.assertIn("[GIT]", dlg._title)
                dlg.btn_copy_diff.click()
                clip = qt_ns["QApplication"].clipboard().text()
                self.assertIn("--- a/보고서_초안.py (HEAD)", clip)
                self.assertIn("+++ b/보고서_초안.py (Working Tree)", clip)
                self.assertIn("+    return 'v2_updated'", clip)

                # Non-Git folder SnapshotStore E2E in isolated profile dir
                non_git = self.base / f"non_git_proj_{idx}"
                non_git.mkdir(parents=True)
                (non_git / "config.ini").write_text("port=8080\n", encoding="utf-8", newline="\n")
                tab.navigate_to(str(non_git))
                meta = ctrl.save_current_directory_snapshot()
                self.assertIsNotNone(meta)
                self.assertEqual(meta["file_count"], 1)
                (non_git / "config.ini").write_text("port=9090\n", encoding="utf-8", newline="\n")
                ctrl._invalidate_radar_cache_for_tree(str(non_git))
                ctrl.schedule_tab_radar_scan(tab, immediate=True)
                ctrl.wait_for_radar_scans(timeout=5.0)
                ng_rows = {
                    tab.table.item(r, 0).text(): r
                    for r in range(tab.table.rowCount())
                    if tab.table.item(r, 0) is not None
                }
                self.assertIn("[Δ M]", tab.table.item(ng_rows["config.ini"], 2).text())
                self.assertTrue(ctrl.delete_current_directory_snapshot())
                win.close()


# ===========================================================================
# 4. Mode B — Real PyQt6 Offscreen GUI Subprocess Probe (자동 감지 실행)
# ===========================================================================
def _run_real_pyqt6_offscreen_probe(module_name: str, work_folder: Path) -> None:
    from PyQt6.QtCore import QPoint, QTimer, Qt
    from PyQt6.QtGui import QTextOption
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    # Inject reference pyquaddir_xray_diff only if real module is not yet placed in ROOT
    if importlib.util.find_spec("pyquaddir_xray_diff") is None:
        sys.modules["pyquaddir_xray_diff"] = build_reference_xray_diff_module()

    qmod = importlib.import_module(module_name)
    prof = work_folder / "profile"
    prof.mkdir(parents=True, exist_ok=True)
    qmod.set_active_profile(str(prof))

    repo = work_folder / "repo"
    sub = repo / "pkg"
    sub.mkdir(parents=True, exist_ok=True)
    long_name = "2026년_상반기_차세대_정보시스템_고도화_사업_제안서_최종본_검토자료.txt"
    (repo / long_name).write_text("baseline line 1\n", encoding="utf-8", newline="\n")
    for i in range(45):
        (repo / f"item_{i:03d}.txt").write_text("unchanged\n", encoding="utf-8", newline="\n")
    (sub / "mod.py").write_text("X = 1\n", encoding="utf-8", newline="\n")

    qmod.save_app_config(
        {
            "pane_tabs": [[str(repo)]] * 4,
            "pane_active_tab_indices": [0] * 4,
            "pane_tab_view_modes": [["details"]] * 4,
            "window_geometry": [0, 0, 1520, 940, False],
            "layout_mode": "quad",
        }
    )

    orig_exec = QApplication.exec
    errors: List[str] = []

    def _exercise() -> None:
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        try:
            win._is_initializing = False
            ctrl = win._addons_controller
            snap_dir = prof / "snapshots"
            assert not snap_dir.exists(), "Snapshots dir must not exist before save"

            # Save snapshot & create changes
            from pyquaddir_menu_selftest import wait_for_jobs
            ctrl.save_current_directory_snapshot()
            wait_for_jobs(win)
            assert snap_dir.exists() and any(snap_dir.iterdir())
            (repo / long_name).write_text("baseline line 1\nadded line 2\n", encoding="utf-8", newline="\n")
            (sub / "mod.py").write_text("X = 2\n", encoding="utf-8", newline="\n")

            tab = win.active_pane().current_tab()
            ctrl._invalidate_radar_cache_for_tree(str(repo))
            ctrl.schedule_tab_radar_scan(tab, immediate=True)
            ctrl.wait_for_radar_scans(timeout=4.0)
            from pyquaddir_menu_selftest import wait_for_jobs
            wait_for_jobs(win)

            row = next(i for i in range(tab.table.rowCount()) if tab.table.item(i, 0).text() == long_name)
            assert "[" in tab.table.item(row, 2).text()
            tab.table.selectRow(row)
            wait_for_jobs(win)

            # Verify details regression at 780x420
            win.resize(780, 360)
            wait_for_jobs(win)
            tab.table.verticalScrollBar().setValue(12)
            before = (
                win.active_pane_index,
                win.active_pane().tab_widget.currentIndex(),
                tab.view_mode,
                tab.table.verticalScrollBar().value(),
            )
            win.toggle_inspector_pane("details", True)
            wait_for_jobs(win)
            insp = win.inspector_pane
            assert not insp.btn_diff_mode.isVisible()
            assert not insp.img_label.isVisible()
            assert insp.width() == 320
            assert insp.meta_label.wordWrapMode() == QTextOption.WrapMode.WrapAnywhere
            assert "액세스한 날짜" in insp.meta_label.toPlainText()
            vbar = insp.meta_label.verticalScrollBar()
            assert vbar.maximum() > 0
            QTest.mouseClick(insp.btn_close, Qt.MouseButton.LeftButton)
            wait_for_jobs(win)
            after = (
                win.active_pane_index,
                win.active_pane().tab_widget.currentIndex(),
                tab.view_mode,
                tab.table.verticalScrollBar().value(),
            )
            assert before == after, (before, after)

            # Verify preview inline diff & directory X-Ray
            win.resize(1520, 940)
            win.toggle_inspector_pane("preview", True)
            wait_for_jobs(win)
            assert insp.btn_diff_mode.isVisible()
            assert insp.html_browser.isVisible()
            assert "added line 2" in insp.html_browser.toPlainText()

            QTest.mouseClick(insp.btn_diff_mode, Qt.MouseButton.LeftButton)
            wait_for_jobs(win)
            assert insp.text_preview.isVisible()

            insp.inspect_path(str(repo))
            ctrl.wait_for_radar_scans(timeout=4.0)
            wait_for_jobs(win)
            assert insp.html_browser.isVisible()

            # Detailed diff dialog + clipboard copy
            tab.select_specific_file(str(repo / long_name))
            dlg = ctrl.open_selected_file_diff_dialog(modal=False)
            wait_for_jobs(win)
            assert dlg is not None and dlg.isVisible()
            QTest.mouseClick(dlg.btn_copy_diff, Qt.MouseButton.LeftButton)
            wait_for_jobs(win)
            assert "+added line 2" in app.clipboard().text()
        except BaseException:
            import traceback
            errors.append(traceback.format_exc())
        finally:
            win.close()
            app.quit()

    def _hooked_exec(_self: Any = None) -> int:
        QTimer.singleShot(350, _exercise)
        return orig_exec()

    QApplication.exec = _hooked_exec  # type: ignore[method-assign]
    try:
        qmod.run_pyqt6_app()
    except SystemExit as exc:
        assert exc.code == 0
    assert not errors, "\n".join(errors)


@unittest.skipUnless(HAS_PYQT6, "PyQt6 not installed in current Python runtime; AST semantic suite ran in full")
class TestPhase1RealPyQt6OffscreenGUI(unittest.TestCase):
    def test_08_real_pyqt6_offscreen_both_entrypoints(self) -> None:
        for mod_name in ("pyquaddir", "q_dir"):
            with self.subTest(module=mod_name), tempfile.TemporaryDirectory(prefix=f"p1_qt_{mod_name}_") as tmp:
                env = dict(
                    os.environ,
                    QT_QPA_PLATFORM="offscreen",
                    PYTHONUTF8="1",
                    HOME=tmp,
                    USERPROFILE=tmp,
                    APPDATA=tmp,
                    LOCALAPPDATA=tmp,
                )
                proc = subprocess.run(
                    [sys.executable, "-B", str(Path(__file__).resolve()), "--qt-probe", mod_name, tmp],
                    cwd=str(ROOT),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=45,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertNotIn("RuntimeError", proc.stderr)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--qt-probe":
        _run_real_pyqt6_offscreen_probe(sys.argv[2], Path(sys.argv[3]))
    else:
        unittest.main(verbosity=2)
