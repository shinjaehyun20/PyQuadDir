# File: tests/test_eight_panes.py
"""8패널 지연 생성 엔진, 보드 1/2 전환, 슬롯 스왑, 3x2/4x2, 4+4 하위호환 및 검색 통합 테스트."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pyquaddir_presets import _valid


def test_presets_valid_supports_4_6_8_panes_and_rejects_bad() -> None:
    def make_pane(path: str) -> dict:
        return {"index": 0, "tabs": [{"path": path, "name": "", "view": "details"}]}

    base_path = str(PROJECT_ROOT)
    p4 = {"layout": "quad", "active": 3, "sizes": {"main": [500, 500], "top": [500, 500], "bottom": [500, 500]}, "panes": [make_pane(base_path)] * 4}
    p6 = {"layout": "3x2", "active": 5, "sizes": {"main": [500, 500], "top": [300, 300, 300], "bottom": [300, 300, 300]}, "panes": [make_pane(base_path)] * 6}
    p8 = {"layout": "4x2", "active": 7, "sizes": {"main": [500, 500], "top": [250, 250, 250, 250], "bottom": [250, 250, 250, 250]}, "panes": [make_pane(base_path)] * 8}
    bad_count = dict(p4, panes=[make_pane(base_path)] * 5)
    bad_active = dict(p4, active=4)
    bad_sizes = dict(p6, sizes={"main": [500, 500], "top": [500, 500]})
    bad_mode_mismatch = dict(p4, layout="4x2")
    valid_board2_quad = dict(p8, layout="quad", active=7, sizes=p4["sizes"])
    bad_quad4_active = dict(p4, layout="quad", active=4)
    bad_missing_rows = dict(p6, sizes={"main": [500, 500]})

    assert _valid(p4, {"details"}) is True
    assert _valid(p6, {"details"}) is True
    assert _valid(p8, {"details"}) is True
    assert _valid(valid_board2_quad, {"details"}) is True
    assert _valid(bad_count, {"details"}) is False
    assert _valid(bad_active, {"details"}) is False
    assert _valid(bad_sizes, {"details"}) is False
    assert _valid(bad_mode_mismatch, {"details"}) is False
    assert _valid(bad_quad4_active, {"details"}) is False
    assert _valid(bad_missing_rows, {"details"}) is False


def test_eight_pane_lazy_board_swap_wide_grid_and_search_qt() -> None:
    probe_code = f"""
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path({str(PROJECT_ROOT)!r})
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

import pyquaddir as mod
import pyquaddir_search as psearch

with tempfile.TemporaryDirectory(prefix="eight_panes_") as tmp:
    base = Path(tmp)
    dirs = []
    for i in range(8):
        d = base / f"pane_{{i + 1}}"
        d.mkdir()
        (d / f"hit_{{i + 1}}.txt").write_text(f"data {{i + 1}}", encoding="utf-8")
        dirs.append(d)

    profile = base / "profile"
    profile.mkdir()
    cfg = {{
        "layout_mode": "quad",
        "preferred_desktop_layout": "quad",
        "pane_tabs": [[str(dirs[i])] for i in range(4)],
        "pane_active_tab_indices": [0, 0, 0, 0],
        "pane_tab_view_modes": [["details"] for _ in range(4)],
        "extra_panes": [
            {{"tabs": [str(dirs[4 + j])], "active_tab": 0, "view_modes": ["details"], "name": f"확장{{5 + j}}", "compact": j == 1}}
            for j in range(4)
        ],
        "viewport_board": 0,
        "viewport_slot_map": [0, 1, 2, 3],
        "active_pane_index": 0,
        "active_pane_v2": 0,
    }}
    (profile / "qdir_config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    mod.set_active_profile(str(profile))

    errors = []
    original_exec = QApplication.exec

    def check():
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        try:
            win.show()
            win.resize(1920, 1032)
            app.processEvents()
            win._finish_initial_startup()

            # 1. 부팅 시 지연 생성 검증: #1~#4만 생성, #5~#8은 DTO 유지
            assert len(win.panes) == 4, len(win.panes)
            assert len(win._extra_pane_specs) == 4

            # 2. 미열람 #5~#8 설정 무손실 보존 라운드트립
            win.save_config()
            saved = json.loads((profile / "qdir_config.json").read_text(encoding="utf-8"))
            assert len(saved["pane_tabs"]) == 4
            assert len(saved["extra_panes"]) == 4
            assert saved["extra_panes"][0]["name"] == "확장5"
            assert saved["extra_panes"][0]["tabs"] == [str(dirs[4])]
            assert saved["extra_panes"][1]["compact"] is True
            assert 0 <= saved["active_pane_index"] < 4

            # 3. Ctrl+F scope=4: 미생성 #5~#8 탭까지 포함 검색
            api = {{
                "format_size": mod.format_size_bytes,
                "TEXT_PREVIEW_EXTENSIONS": getattr(mod, "TEXT_PREVIEW_EXTENSIONS", {{".txt"}}),
                "HTML_EXTENSIONS": getattr(mod, "HTML_EXTENSIONS", {{".html"}}),
                "read_text_file_smart": mod.read_text_file_smart,
            }}
            page = psearch.start(win, win.panes[0], str(dirs[0]), [], {{"scope": 4, "name": "hit_"}}, api)
            for _ in range(80):
                app.processEvents()
                if not page.running:
                    break
                time.sleep(0.05)
            found = {{Path(r[0]).name for r in page.model.paths}}
            assert found == {{f"hit_{{i + 1}}.txt" for i in range(8)}}, found
            # 검색만으로 #5~#8 위젯을 깨우지 않음
            assert len(win.panes) == 4, f"dormant search should not hydrate panes: {{len(win.panes)}}"

            # 4. 보드 2 전환 (#5~#8 활성화) + 훅 등록 검증
            win.set_board(1)
            app.processEvents()
            assert len(win.panes) == 8
            assert win.slot_map == [4, 5, 6, 7]
            assert win.active_pane_index in [4, 5, 6, 7]
            for i in range(4, 8):
                bar = win.panes[i].tab_widget.tabBar()
                assert bar in win.file_work.bars, f"pane {{i}} tabBar missing from file_work.bars"
                assert i in win.workspace_ui.header_buttons, f"pane {{i}} header missing"
            assert win.workspace_ui.pane_alias(4) == "확장5"
            assert 5 in win.workspace_ui.compact

            # 5. 포커스 안전 불변식: #6 활성 상태에서 보드 1 전환 시 동일 슬롯(1번 자리 → #2)으로 포커스 이동
            win._set_active_pane(5)
            win.set_board(0)
            app.processEvents()
            assert win.active_pane_index == 1, win.active_pane_index
            assert not win.panes[5].hasFocus()

            # 5b. 2h 모드에서 숨김 패널 focus_logical_pane 호출 시 가시 보드로 전환
            win.set_layout_mode("2h")
            app.processEvents()
            win.focus_logical_pane(6)
            app.processEvents()
            assert win.current_layout_mode == "quad"
            assert win.active_pane_index == 6
            assert 6 in win.slot_map
            win.set_board(0)
            app.processEvents()

            # 6. 슬롯 스왑 (중복 금지 & 맞교환)
            win.swap_pane_into_slot(2, 6)
            app.processEvents()
            assert win.slot_map == [0, 1, 6, 3], win.slot_map
            assert len(set(win.slot_map)) == 4
            assert win.active_board == -1
            win.swap_pane_into_slot(0, 3)
            app.processEvents()
            assert win.slot_map == [3, 1, 6, 0], win.slot_map

            # 7. 3x2 (6분할) 및 4x2 (8분할) 레이아웃 + 스플리터 열 수 검증
            win.set_layout_mode("3x2")
            app.processEvents()
            assert win.top_splitter.count() == 3 and win.bottom_splitter.count() == 3
            win.set_layout_mode("4x2")
            app.processEvents()
            assert win.top_splitter.count() == 4 and win.bottom_splitter.count() == 4
            for i in range(8):
                assert not win.panes[i].isHidden(), f"pane {{i}} should be visible in 4x2"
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
