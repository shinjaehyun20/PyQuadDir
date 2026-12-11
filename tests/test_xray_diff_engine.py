"""Dedicated unit test suite for PyQuadDir v3.2.0 Phase 1 (`pyquaddir_xray_diff.py`).

Covers:
1. Strict stdlib-only import audit + symlink loop & Windows reparse-point / CREATE_NO_WINDOW defense.
2. Real Git repository lifecycle (`git init` / `commit` / Korean filenames / `git mv` rename /
   untracked + heavy folder exclusion / 3-level deep subfolder bubble-up badge counts / HEAD reader).
3. `SnapshotStore` isolation (zero target folder pollution, lazy storage creation), save/restore,
   modify/add/delete detection, same-content touch resilience, CP949 & UTF-8 text vs binary filtering.
4. Unified radar routing (`prefer_snapshot` on dual Git+Snapshot), line-level diff bundle
   (Git & Snapshot modified, untracked/added `+` preview, renamed), 2-level X-Ray limits & sorting,
   Qt 6 `QTextBrowser` HTML compatibility (table-only, zero flex/grid), and XSS escaping.
5. Mathematical WCAG 2.1 relative-luminance contrast verification (`>= 4.5:1`, core `>= 7.0:1`)
   across ALL palette pairs AND all extracted inline foreground/background pairs in light & dark HTML.
6. `AsyncScanCoordinator` concurrency, per-slot generation token invalidation, and clean shutdown.
"""

import ast
import html.parser
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import pyquaddir_xray_diff as xdiff  # noqa: E402

Path = pathlib.Path

ALLOWED_STDLIB_MODULES = frozenset(
    {
        "os",
        "sys",
        "stat",
        "pathlib",
        "hashlib",
        "zlib",
        "base64",
        "json",
        "time",
        "datetime",
        "difflib",
        "subprocess",
        "html",
        "threading",
        "concurrent",
        "concurrent.futures",
    }
)


def _parse_style_colors(style_attr: str) -> dict[str, str]:
    """Parse inline CSS declaration string into property -> value map."""
    props: dict[str, str] = {}
    for chunk in style_attr.split(";"):
        if ":" not in chunk:
            continue
        k, v = chunk.split(":", 1)
        props[k.strip().lower()] = v.strip()
    return props


class _InlineColorPairExtractor(html.parser.HTMLParser):
    """Walk HTML tree tracking inherited background-color & color to audit contrast."""

    def __init__(self, root_bg: str, root_fg: str) -> None:
        super().__init__()
        self._stack: list[tuple[str, str]] = [(root_bg, root_fg)]
        self.text_color_pairs: list[tuple[str, str, str]] = []
        self.forbidden_css_tokens: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        cur_bg, cur_fg = self._stack[-1]
        attr_map = dict(attrs)
        style_raw = attr_map.get("style") or ""
        lowered = style_raw.lower()
        if "flex" in lowered or "grid" in lowered:
            self.forbidden_css_tokens.append(style_raw)
        parsed = _parse_style_colors(style_raw)
        new_bg = parsed.get("background-color", cur_bg)
        new_fg = parsed.get("color", cur_fg)
        self._stack.append((new_bg, new_fg))

    def handle_endtag(self, tag: str) -> None:
        if len(self._stack) > 1:
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        if data.strip():
            bg, fg = self._stack[-1]
            self.text_color_pairs.append((fg, bg, data.strip()[:40]))


class TestSecurityAndImportGuardrails(unittest.TestCase):
    """Verify strict stdlib imports, symlink/reparse defenses, and CREATE_NO_WINDOW."""

    def test_strict_stdlib_imports_only(self) -> None:
        src_path = Path(xdiff.__file__).resolve()
        tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module)
        disallowed = imported - ALLOWED_STDLIB_MODULES
        self.assertEqual(
            disallowed,
            set(),
            f"Found disallowed external/non-whitelisted imports: {disallowed}",
        )

    def test_symlink_loop_and_windows_reparse_point_defense(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "sandbox_dir"
            base.mkdir()
            real_file = base / "normal.txt"
            real_file.write_text("safe", encoding="utf-8", newline="\n")
            self.assertFalse(xdiff.is_reparse_or_symlink(real_file))

            # Windows junctions exercise reparse handling without developer mode.
            loop_link = base / "infinite_loop"
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(base), str(loop_link))
                self.addCleanup(lambda: loop_link.rmdir() if loop_link.exists() else None)
            else:
                os.symlink(base, loop_link, target_is_directory=True)
            self.assertTrue(xdiff.is_reparse_or_symlink(loop_link))

            with os.scandir(base) as it:
                by_name = {e.name: e for e in it}
            self.assertFalse(xdiff.is_reparse_or_symlink(by_name["normal.txt"]))
            self.assertTrue(xdiff.is_reparse_or_symlink(by_name["infinite_loop"]))

            # Verify SnapshotStore and build_directory_xray never get trapped in loop_link
            store = xdiff.SnapshotStore(Path(tmp) / "snaps")
            snap_meta = store.save_snapshot(base)
            self.assertEqual(snap_meta["file_count"], 1)
            xray = xdiff.build_directory_xray(base)
            self.assertEqual(xray["summary"]["direct_dir_count"], 0)
            self.assertEqual(xray["summary"]["direct_file_count"], 1)

            # Simulate Windows junction / reparse point attribute (0x0400)
            fake_reparse_stat = types.SimpleNamespace(
                st_mode=0o040755,
                st_file_attributes=0x0400,
                st_reparse_tag=0,
            )
            with mock.patch("pyquaddir_xray_diff.os.lstat", return_value=fake_reparse_stat):
                self.assertTrue(xdiff.is_reparse_or_symlink(real_file))

    def test_windows_create_no_window_flag_conditional(self) -> None:
        with mock.patch.object(xdiff.os, "name", "nt"):
            nt_kwargs = xdiff._build_subprocess_kwargs(3.0)
            self.assertEqual(nt_kwargs.get("creationflags"), 0x08000000)

        with mock.patch.object(xdiff.os, "name", "posix"):
            posix_kwargs = xdiff._build_subprocess_kwargs(3.0)
            self.assertNotIn("creationflags", posix_kwargs)


class TestGitWorkingTreeEngine(unittest.TestCase):
    """End-to-end verification of Engine A with a real temporary Git repository."""

    def _git(self, repo: Path, *args: str) -> None:
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "PyQuadDir Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "PyQuadDir Tester",
            "GIT_COMMITTER_EMAIL": "tester@example.com",
        }
        subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )

    def test_git_korean_modify_rename_untracked_heavy_ignore_and_3level_bubbleup(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "한글프로젝트"
            repo.mkdir(parents=True)
            self._git(repo, "init")

            mod_file = repo / "보고서_초안.txt"
            mod_file.write_text("1줄 원본\n2줄 유지\n", encoding="utf-8", newline="\n")

            old_rename = repo / "이전_설계서.md"
            old_rename.write_text("# 설계서\n원본 내용\n", encoding="utf-8", newline="\n")

            del_file = repo / "삭제예정.txt"
            del_file.write_text("곧 삭제될 파일\n", encoding="utf-8", newline="\n")

            deep_dir = repo / "백엔드" / "엔진" / "코어"
            deep_dir.mkdir(parents=True)
            deep_file_1 = deep_dir / "처리기_한글.py"
            deep_file_1.write_text("x = 1\n", encoding="utf-8", newline="\n")

            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "initial commit")

            # Verify repo root discovery from deep nested directory + worktree .git file
            self.assertEqual(xdiff.find_git_repo_root(deep_dir), repo.resolve())
            submod_dir = Path(tmp) / "worktree_sim"
            submod_dir.mkdir()
            (submod_dir / ".git").write_text("gitdir: ../.git/worktrees/wt\n", encoding="utf-8", newline="\n")
            self.assertEqual(xdiff.find_git_repo_root(submod_dir), submod_dir.resolve())

            # Mutate working tree
            mod_file.write_text("1줄 수정됨!\n2줄 유지\n3줄 추가\n", encoding="utf-8", newline="\n")
            new_rename = repo / "최종_설계서_한글.md"
            self._git(repo, "mv", "이전_설계서.md", "최종_설계서_한글.md")
            new_rename.write_text("# 설계서\n이름 변경 후 추가 수정\n", encoding="utf-8", newline="\n")
            del_file.unlink()

            untracked_direct = repo / "미추적_메모.txt"
            untracked_direct.write_text("새 메모 1줄\n새 메모 2줄\n", encoding="utf-8", newline="\n")

            deep_file_1.write_text("x = 2\n", encoding="utf-8", newline="\n")
            (deep_dir / "신규모듈_2.py").write_text("y = 10\n", encoding="utf-8", newline="\n")
            (repo / "백엔드" / "라우터.py").write_text("route = True\n", encoding="utf-8", newline="\n")

            for heavy in (".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"):
                h_dir = repo / heavy / "pkg"
                h_dir.mkdir(parents=True)
                (h_dir / "junk.py").write_text("ignored = True\n", encoding="utf-8", newline="\n")

            res = xdiff.scan_git_working_tree_changes(repo)
            self.assertIsNotNone(res)
            assert res is not None
            self.assertEqual(res["engine"], "git")
            self.assertEqual(res["repo_root"], str(repo.resolve()))
            self.assertEqual(res["target_dir"], str(repo.resolve()))

            badges = res["direct_file_badges"]
            self.assertEqual(badges.get("보고서_초안.txt"), "M")
            self.assertEqual(badges.get("최종_설계서_한글.md"), "R")
            self.assertNotIn("이전_설계서.md", badges)
            self.assertEqual(badges.get("삭제예정.txt"), "D")
            self.assertEqual(badges.get("미추적_메모.txt"), "?")

            self.assertEqual(res["direct_folder_counts"].get("백엔드"), 3)
            self.assertEqual(res["direct_folder_badges"].get("백엔드"), "Δ 3")
            for heavy in (".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"):
                self.assertNotIn(heavy, res["direct_folder_counts"])

            self.assertEqual(res["total_changed"], 7)

            # Verify get_git_head_text on tracked vs untracked files
            head_txt, head_sha, hint = xdiff.get_git_head_text(mod_file)
            self.assertEqual(hint, "OK")
            self.assertEqual(head_txt, "1줄 원본\n2줄 유지\n")
            self.assertIsNotNone(head_sha)

            u_txt, u_sha, u_hint = xdiff.get_git_head_text(untracked_direct)
            self.assertIsNone(u_txt)
            self.assertIsNone(u_sha)
            self.assertEqual(u_hint, "A_OR_UNTRACKED")

            # Verify Git diff bundles: Modified, Untracked `?` full `+`, Renamed `R`
            diff_mod = xdiff.compute_file_diff_bundle(mod_file)
            self.assertIsNotNone(diff_mod)
            assert diff_mod is not None
            self.assertEqual(diff_mod["source"], "git")
            self.assertEqual(diff_mod["status"], "M")
            self.assertEqual(diff_mod["added_lines"], 2)
            self.assertEqual(diff_mod["removed_lines"], 1)

            diff_untracked = xdiff.compute_file_diff_bundle(untracked_direct)
            self.assertIsNotNone(diff_untracked)
            assert diff_untracked is not None
            self.assertEqual(diff_untracked["status"], "?")
            self.assertEqual(diff_untracked["added_lines"], 2)
            self.assertEqual(diff_untracked["removed_lines"], 0)

            diff_renamed = xdiff.compute_file_diff_bundle(new_rename)
            self.assertIsNotNone(diff_renamed)
            assert diff_renamed is not None
            self.assertEqual(diff_renamed["status"], "R")
            self.assertEqual(diff_renamed["added_lines"], 1)
            self.assertEqual(diff_renamed["removed_lines"], 1)

            # Verify Unified Radar selection when both Git and Snapshot exist
            snap_store = xdiff.SnapshotStore(Path(tmp) / "dual_snapshots")
            snap_store.save_snapshot(repo)
            radar_git = xdiff.scan_directory_change_radar(
                repo, snapshot_store=snap_store, prefer_snapshot=False
            )
            self.assertIsNotNone(radar_git)
            assert radar_git is not None
            self.assertEqual(radar_git["engine"], "git")
            self.assertIn("snapshot_summary", radar_git)

            radar_snap = xdiff.scan_directory_change_radar(
                repo, snapshot_store=snap_store, prefer_snapshot=True
            )
            self.assertIsNotNone(radar_snap)
            assert radar_snap is not None
            self.assertEqual(radar_snap["engine"], "snapshot")


class TestSnapshotStoreEngine(unittest.TestCase):
    """Verify isolated SnapshotStore storage, zero target pollution, and compare schema."""

    def test_snapshot_lifecycle_isolation_and_binary_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "workspace_non_git"
            target.mkdir()
            profile_snapshots = root / "isolated_profile" / "snapshots"

            # Reject storage_dir inside target directory
            bad_store = xdiff.SnapshotStore(target / ".hidden_snapshots")
            with self.assertRaises(ValueError):
                bad_store.save_snapshot(target)
            self.assertFalse((target / ".hidden_snapshots").exists())

            # Instantiation + queries MUST NOT create storage_dir prematurely
            store = xdiff.SnapshotStore(profile_snapshots)
            self.assertFalse(profile_snapshots.exists())
            self.assertFalse(store.has_snapshot(target))
            self.assertIsNone(store.find_covering_snapshot_dir(target))
            self.assertIsNone(store.get_snapshot_meta(target))

            f_utf8 = target / "노트_utf8.txt"
            f_utf8.write_text("가나다\n라마바\n", encoding="utf-8", newline="\n")

            f_cp949 = target / "레거시_cp949.txt"
            f_cp949.write_bytes("안녕 한글 CP949\n둘째줄\n".encode("cp949"))

            f_same = target / "동일내용.txt"
            f_same.write_text("변함없음\n", encoding="utf-8", newline="\n")

            f_del = target / "지워질파일.txt"
            f_del.write_text("곧 삭제\n", encoding="utf-8", newline="\n")

            f_bin = target / "image.bin"
            f_bin.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\x00\xfe")

            deep = target / "하위폴더" / "중간" / "끝단"
            deep.mkdir(parents=True)
            f_deep = deep / "깊은파일.py"
            f_deep.write_text("val = 100\n", encoding="utf-8", newline="\n")

            outside = root / "unrelated"
            outside.mkdir()
            (outside / "sample.txt").write_text("unrelated", encoding="utf-8", newline="\n")
            linked = target / "linked-directory"
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(outside), str(linked))
            else:
                os.symlink(outside, linked, target_is_directory=True)

            before_entries = {p.name for p in target.iterdir()}
            meta = store.save_snapshot(target)
            after_entries = {p.name for p in target.iterdir()}

            # Target directory MUST have zero hidden/extra files created
            self.assertEqual(before_entries, after_entries)
            self.assertTrue(profile_snapshots.is_dir())
            self.assertTrue(store.has_snapshot(target))
            self.assertEqual(
                os.path.normcase(str(store.find_covering_snapshot_dir(deep))),
                os.path.normcase(str(target)),
            )
            self.assertEqual(meta["file_count"], 6)

            b_utf8 = store.get_baseline_text(f_utf8)
            self.assertIsNotNone(b_utf8)
            assert b_utf8 is not None
            self.assertEqual(b_utf8["text"], "가나다\n라마바\n")
            self.assertEqual(b_utf8["status"], "UNCHANGED")

            b_cp949 = store.get_baseline_text(f_cp949)
            self.assertIsNotNone(b_cp949)
            assert b_cp949 is not None
            self.assertEqual(b_cp949["text"], "안녕 한글 CP949\n둘째줄\n")

            b_bin = store.get_baseline_text(f_bin)
            self.assertIsNotNone(b_bin)
            assert b_bin is not None
            self.assertIsNone(b_bin["text"])
            self.assertTrue(b_bin["is_binary"])
            self.assertIsNone(xdiff.compute_file_diff_bundle(f_bin, snapshot_store=store))

            # Modify, Add, Delete, and Touch-without-content-change
            f_utf8.write_text("가나다\n수정된줄!\n", encoding="utf-8", newline="\n")
            f_del.unlink()
            (target / "신규추가.md").write_text("# 신규\n", encoding="utf-8", newline="\n")
            f_deep.write_text("val = 999\n", encoding="utf-8", newline="\n")
            (deep / "깊은신규.py").write_text("added = True\n", encoding="utf-8", newline="\n")

            future_ns = time.time_ns() + 50_000_000_000
            os.utime(f_same, ns=(future_ns, future_ns))

            cmp_res = store.compare_directory(target)
            self.assertIsNotNone(cmp_res)
            assert cmp_res is not None
            self.assertEqual(cmp_res["engine"], "snapshot")
            self.assertEqual(cmp_res["direct_file_badges"].get("노트_utf8.txt"), "M")
            self.assertEqual(cmp_res["direct_file_badges"].get("신규추가.md"), "+")
            self.assertEqual(cmp_res["direct_file_badges"].get("지워질파일.txt"), "D")
            self.assertNotIn("동일내용.txt", cmp_res["direct_file_badges"])
            self.assertEqual(cmp_res["direct_folder_counts"].get("하위폴더"), 2)
            self.assertEqual(cmp_res["direct_folder_badges"].get("하위폴더"), "Δ 2")
            self.assertEqual(cmp_res["total_changed"], 5)
            self.assertTrue(bool(cmp_res.get("snapshot_created_at")))

            sub_cmp = store.compare_directory(target / "하위폴더")
            self.assertIsNotNone(sub_cmp)
            assert sub_cmp is not None
            self.assertEqual(sub_cmp["total_changed"], 2)
            self.assertEqual(sub_cmp["direct_folder_badges"].get("중간"), "Δ 2")

            self.assertTrue(store.delete_snapshot(target))
            self.assertFalse(store.has_snapshot(target))


class TestDiffXrayRenderAndWcagContrast(unittest.TestCase):
    """Verify diff calculation, XSS escaping, Qt 6 table HTML, and mathematical WCAG contrast."""

    def test_diff_bundle_xss_escape_xray_sorting_caps_and_rendering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "xss_project"
            proj.mkdir()
            (proj / "zzz_folder").mkdir()
            (proj / "zzz_folder" / "nested.py").write_text("print(1)\n", encoding="utf-8", newline="\n")

            # 8 distinct extensions & >25 lines README with XSS vector
            for idx, ext in enumerate((".py", ".md", ".txt", ".json", ".toml", ".ini", ".cfg", ".csv")):
                p = proj / f"aaa_item_{idx}{ext}"
                p.write_text(f"data={idx}\n", encoding="utf-8", newline="\n")

            readme_lines = [
                "# 프로젝트 소개",
                "<script>alert('xss_readme')</script>",
                *[f"설명 라인 {i}" for i in range(1, 32)],
            ]
            (proj / "README.md").write_text("\n".join(readme_lines) + "\n", encoding="utf-8", newline="\n")

            code_file = proj / "app.py"
            code_file.write_text("title = '<b>old</b>'\nkeep = 1\n", encoding="utf-8", newline="\n")

            store = xdiff.SnapshotStore(root / "snap_store")
            store.save_snapshot(proj)

            code_file.write_text(
                "title = '<script>alert(1)</script>'\nkeep = 1\n"
                + "\n".join(f"line_{k} = {k}" for k in range(12))
                + "\n",
                encoding="utf-8",
             newline="\n")
            added_file = proj / "신규스크립트.py"
            added_file.write_text("img = '<img src=x onerror=alert(2)>'\n", encoding="utf-8", newline="\n")

            radar = xdiff.scan_directory_change_radar(proj, snapshot_store=store)
            self.assertIsNotNone(radar)
            assert radar is not None
            self.assertEqual(radar["engine"], "snapshot")

            bundle_mod = xdiff.compute_file_diff_bundle(code_file, snapshot_store=store)
            self.assertIsNotNone(bundle_mod)
            assert bundle_mod is not None
            self.assertEqual(bundle_mod["status"], "M")
            self.assertEqual(bundle_mod["added_lines"], 13)
            self.assertEqual(bundle_mod["removed_lines"], 1)

            bundle_add = xdiff.compute_file_diff_bundle(added_file, snapshot_store=store)
            self.assertIsNotNone(bundle_add)
            assert bundle_add is not None
            self.assertEqual(bundle_add["status"], "+")
            self.assertEqual(bundle_add["added_lines"], 1)
            self.assertEqual(bundle_add["removed_lines"], 0)

            xray = xdiff.build_directory_xray(proj, radar=radar)
            self.assertEqual(xray["summary"]["direct_dir_count"], 1)
            # Folders-first sorting in mini_tree (`zzz_folder` before `aaa_item_0.py`)
            self.assertTrue(xray["mini_tree"][0]["is_dir"])
            self.assertEqual(xray["mini_tree"][0]["name"], "zzz_folder")
            # Capped at top 6 extensions, recent 5 files, and 25 README lines
            self.assertEqual(len(xray["top_extensions"]), 6)
            self.assertEqual(len(xray["recent_files"]), 5)
            self.assertIsNotNone(xray["doc_excerpt"])
            self.assertEqual(len(xray["doc_excerpt"]["lines"]), 25)
            self.assertTrue(xray["doc_excerpt"]["truncated"])

            for dark in (False, True):
                diff_html = xdiff.render_unified_diff_html(
                    bundle_mod, dark_mode=dark, max_lines=8
                )
                add_html = xdiff.render_unified_diff_html(bundle_add, dark_mode=dark)
                xray_html = xdiff.render_directory_xray_html(xray, dark_mode=dark)

                self.assertIn("생략됨", diff_html)
                for rendered in (diff_html, add_html, xray_html):
                    self.assertIn("<table", rendered)
                    self.assertNotIn("<script>", rendered)
                    self.assertNotIn("<img src=x", rendered)
                    if dark:
                        self.assertIn("#0F172A", rendered)
                self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", diff_html)
                self.assertIn("&lt;script&gt;alert(&#x27;xss_readme&#x27;)&lt;/script&gt;", xray_html)

                pal = xdiff.DIFF_XRAY_PALETTES["dark" if dark else "light"]
                for rendered in (diff_html, add_html, xray_html):
                    extractor = _InlineColorPairExtractor(pal["page_bg"], pal["body_fg"])
                    extractor.feed(rendered)
                    self.assertEqual(
                        extractor.forbidden_css_tokens,
                        [],
                        f"Qt QTextBrowser forbidden flex/grid found: {extractor.forbidden_css_tokens}",
                    )
                    self.assertGreater(len(extractor.text_color_pairs), 0)
                    for fg_hex, bg_hex, sample in extractor.text_color_pairs:
                        ratio = xdiff.wcag_contrast_ratio(fg_hex, bg_hex)
                        self.assertGreaterEqual(
                            ratio,
                            4.5,
                            f"WCAG AA failure ({ratio:.2f}:1) for {fg_hex} on {bg_hex} ({sample!r})",
                        )

    def test_wcag_palette_mathematical_aa_and_aaa_thresholds(self) -> None:
        core_pairs = (
            ("body_fg", "page_bg", 7.0),
            ("muted_fg", "page_bg", 7.0),
            ("surface_fg", "surface_bg", 7.0),
            ("surface_muted_fg", "surface_bg", 4.5),
            ("lineno_fg", "lineno_bg", 4.5),
            ("hunk_fg", "hunk_bg", 4.5),
            ("hunk_lineno_fg", "hunk_lineno_bg", 4.5),
            ("add_fg", "add_bg", 7.0),
            ("add_lineno_fg", "add_lineno_bg", 4.5),
            ("del_fg", "del_bg", 7.0),
            ("del_lineno_fg", "del_lineno_bg", 4.5),
            ("badge_mod_fg", "badge_mod_bg", 4.5),
            ("badge_add_fg", "badge_add_bg", 4.5),
            ("badge_del_fg", "badge_del_bg", 4.5),
            ("badge_untracked_fg", "badge_untracked_bg", 4.5),
            ("badge_delta_fg", "badge_delta_bg", 4.5),
            ("banner_fg", "banner_bg", 4.5),
        )
        self.assertEqual(xdiff.DIFF_XRAY_PALETTES["dark"]["page_bg"], "#0F172A")
        for mode_name, pal in xdiff.DIFF_XRAY_PALETTES.items():
            for fg_key, bg_key, min_ratio in core_pairs:
                ratio = xdiff.wcag_contrast_ratio(pal[fg_key], pal[bg_key])
                self.assertGreaterEqual(
                    ratio,
                    min_ratio,
                    f"[{mode_name}] {fg_key} ({pal[fg_key]}) on {bg_key} ({pal[bg_key]}) "
                    f"contrast {ratio:.2f}:1 < {min_ratio}:1",
                )


class TestAsyncScanCoordinator(unittest.TestCase):
    """Verify ThreadPoolExecutor concurrency and per-slot generation invalidation."""

    def test_generation_token_invalidation_and_independent_slots(self) -> None:
        gate = threading.Event()
        started = threading.Event()

        def slow_scan(label: str) -> str:
            started.set()
            gate.wait(timeout=3.0)
            return f"done:{label}"

        coord = xdiff.AsyncScanCoordinator(max_workers=2)
        try:
            tok1, fut1 = coord.submit_latest("pane_left", slow_scan, "folder_old")
            self.assertTrue(started.wait(timeout=2.0))
            self.assertTrue(coord.is_current("pane_left", tok1))

            tok2, fut2 = coord.submit_latest("pane_left", lambda: "folder_new")
            self.assertGreater(tok2, tok1)
            self.assertFalse(coord.is_current("pane_left", tok1))
            self.assertTrue(coord.is_current("pane_left", tok2))

            tok_right, fut_right = coord.submit_latest("pane_right", lambda x: x * 2, 21)
            self.assertTrue(coord.is_current("pane_right", tok_right))
            self.assertTrue(coord.is_current("pane_left", tok2))

            gate.set()
            self.assertTrue(coord.wait_for_all(timeout=5.0))
            self.assertEqual(fut1.result(timeout=1.0), "done:folder_old")
            self.assertEqual(fut2.result(timeout=1.0), "folder_new")
            self.assertEqual(fut_right.result(timeout=1.0), 42)
        finally:
            coord.shutdown()
            self.assertFalse(coord.is_current("pane_left", tok2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
