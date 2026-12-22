# File: tests/test_favorites_gsheet.py
"""즐겨찾기 Google 시트 URL 및 .gsheet 바로가기 열기 테스트."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pyquaddir_work import favorite_kind, parse_favorite_target, resolve_gsheet_url


def test_parse_favorite_target_variants(tmp_path: Path) -> None:
    folder = tmp_path / "proj"
    folder.mkdir()
    gsheet = tmp_path / "WBS.gsheet"
    gsheet.write_text('{"url": "https://docs.google.com/spreadsheets/d/abc/edit"}', encoding="utf-8")
    gdoc = tmp_path / "Spec.gdoc"
    gdoc.write_text('{"doc_id": "doc123"}', encoding="utf-8")

    assert parse_favorite_target(str(folder)) == ("folder", str(folder.resolve()), "proj")
    assert parse_favorite_target(str(gsheet)) == ("gsheet", str(gsheet.resolve()), "WBS")
    assert parse_favorite_target(str(gdoc)) == ("gsheet", str(gdoc.resolve()), "Spec")

    url = "https://docs.google.com/spreadsheets/d/abc123/edit"
    assert parse_favorite_target(url) == ("url", url, "Google 시트")
    assert parse_favorite_target(f'"{url}"') == ("url", url, "Google 시트")
    assert parse_favorite_target("https://docs.google.com/document/d/xyz/edit")[2] == "Google 문서"
    assert parse_favorite_target("https://example.com/board")[2] == "example.com"

    with pytest.raises(ValueError):
        parse_favorite_target("")
    with pytest.raises(ValueError):
        parse_favorite_target(str(tmp_path / "missing_folder"))
    with pytest.raises(ValueError):
        parse_favorite_target("https://")


def test_resolve_gsheet_url_formats(tmp_path: Path) -> None:
    f_url = tmp_path / "direct.gsheet"
    f_url.write_text(json.dumps({"url": "https://docs.google.com/spreadsheets/d/DIRECT_ID/edit"}), encoding="utf-8")
    assert resolve_gsheet_url(f_url) == "https://docs.google.com/spreadsheets/d/DIRECT_ID/edit"

    f_doc_id = tmp_path / "id_only.gsheet"
    f_doc_id.write_text(json.dumps({"doc_id": "SHEET_ID_42"}), encoding="utf-8")
    assert resolve_gsheet_url(f_doc_id) == "https://docs.google.com/spreadsheets/d/SHEET_ID_42/edit"

    f_prefixed = tmp_path / "prefixed.gsheet"
    f_prefixed.write_text(json.dumps({"resource_id": "spreadsheet:XYZ_99"}), encoding="utf-8")
    assert resolve_gsheet_url(f_prefixed) == "https://docs.google.com/spreadsheets/d/XYZ_99/edit"

    f_gdoc = tmp_path / "memo.gdoc"
    f_gdoc.write_text(json.dumps({"doc_id": "DOC_77"}), encoding="utf-8")
    assert resolve_gsheet_url(f_gdoc) == "https://docs.google.com/document/d/DOC_77/edit"

    f_bad = tmp_path / "corrupt.gsheet"
    f_bad.write_text("{not valid json", encoding="utf-8")
    assert resolve_gsheet_url(f_bad) is None


def test_favorite_kind_backwards_compatibility() -> None:
    assert favorite_kind({"name": "홈", "path": r"D:\workspace"}) == "folder"
    assert favorite_kind({"name": "시트", "path": r"G:\내 드라이브\WBS.gsheet"}) == "gsheet"
    assert favorite_kind({"name": "웹", "path": "https://docs.google.com/spreadsheets/d/123/edit"}) == "url"
    assert favorite_kind({"name": "명시", "path": r"D:\any", "kind": "url"}) == "url"


def test_open_favorite_opens_browser_only_on_explicit_click() -> None:
    probe_code = f"""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path({str(PROJECT_ROOT)!r})
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication, QToolButton

import pyquaddir as mod

with tempfile.TemporaryDirectory(prefix="fav_gsheet_") as tmp:
    folder = Path(tmp)
    gsheet = folder / "프로젝트WBS.gsheet"
    gsheet.write_text(json.dumps({{"doc_id": "TEST_SHEET_ID"}}), encoding="utf-8")
    direct_url = "https://docs.google.com/spreadsheets/d/DIRECT_URL_ID/edit"

    mod.set_active_profile(str(folder / "profile"))
    errors = []
    original_exec = QApplication.exec

    def check():
        app = QApplication.instance()
        win = next(w for w in app.topLevelWidgets() if hasattr(w, "panes"))
        try:
            assert not opener.called, "startup must not open browser"
            win.favorites.append({{"name": "직접시트", "path": direct_url, "kind": "url"}})
            win.favorites.append({{"name": "드라이브시트", "path": str(gsheet), "kind": "gsheet"}})
            win._rebuild_favorites_bar()
            app.processEvents()
            assert not opener.called, "rebuilding favorites bar must not open browser"

            btns = {{b.text(): b for b in win.fav_tb.findChildren(QToolButton)}}
            assert "시트 추가" in btns
            assert "직접시트" in btns
            assert "드라이브시트" in btns

            btns["직접시트"].click()
            btns["드라이브시트"].click()
            called_urls = [c.args[0].toString() for c in opener.call_args_list]
            assert called_urls == [
                direct_url,
                "https://docs.google.com/spreadsheets/d/TEST_SHEET_ID/edit",
            ], called_urls
        except BaseException as exc:
            errors.append(repr(exc))
        finally:
            win.close()
            app.quit()

    def exec_probe(self):
        QTimer.singleShot(350, check)
        return original_exec()

    with patch.object(QDesktopServices, "openUrl", return_value=True) as opener, patch.object(
        QApplication, "exec", exec_probe
    ):
        try:
            mod.run_pyqt6_app()
        except SystemExit as exc:
            assert exc.code == 0
    assert not errors, errors
print("FAV_GSHEET_PROBE_OK")
"""
    with tempfile.TemporaryDirectory(prefix="fav_probe_") as tmp:
        script = Path(tmp) / "probe.py"
        script.write_text(probe_code, encoding="utf-8")
        env = os.environ.copy()
        env.update(
            QT_QPA_PLATFORM="offscreen",
            HOME=tmp,
            USERPROFILE=tmp,
            APPDATA=tmp,
            LOCALAPPDATA=tmp,
            XDG_CONFIG_HOME=tmp,
        )
        proc = subprocess.run(
            [sys.executable, "-B", str(script)],
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=45,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "FAV_GSHEET_PROBE_OK" in proc.stdout
