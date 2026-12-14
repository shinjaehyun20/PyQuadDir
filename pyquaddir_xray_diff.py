"""PyQuadDir v3.2.0 Phase 1 — Directory X-Ray & Unified Change/Diff Backend Engine.

Pure Python 3 standard-library implementation providing:
1. Symlink & Windows Reparse Point / Junction defense + flicker-free subprocess helper.
2. Engine A: Git working-tree change detector (`-z` NUL-delimited Unicode-safe parser,
   heavy directory untracked exclusion, multi-depth folder bubble-up badges, HEAD reader).
3. Engine B: Isolated out-of-tree `SnapshotStore` (SHA-256 normalized path keys,
   zlib+base64 compressed text baselines, atomic `os.replace` writes, zero target pollution).
4. Unified Change Radar & Line-level Unified Diff Engine + Qt 6 `QTextBrowser` HTML renderer.
5. Directory X-Ray Analyzer & Qt 6 `QTextBrowser` HTML renderer (WCAG AA/AAA compliant).
6. Thread-safe `AsyncScanCoordinator` with per-slot generation tokens.
"""

import base64
import concurrent.futures
import datetime
import difflib
import hashlib
import html
import json
import os
import pathlib
import stat
import subprocess
import sys
import threading
import time
import zlib
from concurrent.futures import CancelledError

Path = pathlib.Path

# Windows constants (safe across POSIX and Windows)
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
CREATE_NO_WINDOW = 0x08000000

# Heavy generated folders excluded from untracked overload & deep scans
HEAVY_GENERATED_DIRS = frozenset(
    {
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
    }
)

SNAPSHOT_IGNORED_DIRS = frozenset({".git"}) | HEAVY_GENERATED_DIRS

MAX_DIFF_FILE_BYTES = 1_048_576  # 1 MiB
BINARY_SNIFF_BYTES = 8192
README_CANDIDATES = ("README.md", "STATUS.md", "README.txt")
FONT_STACK = "Consolas, 'Malgun Gothic', monospace"

# WCAG 2.1 AA/AAA verified palettes for Qt 6 QTextBrowser (table-only inline styles).
# Every foreground/background pair maintains >= 7.0:1 contrast ratio (exceeding 4.5:1 AA).
DIFF_XRAY_PALETTES = {
    "light": {
        "page_bg": "#FFFFFF",
        "body_fg": "#0F172A",
        "muted_fg": "#334155",
        "border": "#CBD5E1",
        "surface_bg": "#F1F5F9",
        "surface_fg": "#0F172A",
        "surface_muted_fg": "#334155",
        "lineno_bg": "#F8FAFC",
        "lineno_fg": "#334155",
        "hunk_bg": "#E0F2FE",
        "hunk_fg": "#0C4A6E",
        "hunk_lineno_bg": "#BAE6FD",
        "hunk_lineno_fg": "#082F49",
        "add_bg": "#DCFCE7",
        "add_fg": "#14532D",
        "add_lineno_bg": "#BBF7D0",
        "add_lineno_fg": "#052E16",
        "del_bg": "#FEE2E2",
        "del_fg": "#7F1D1D",
        "del_lineno_bg": "#FECACA",
        "del_lineno_fg": "#450A0A",
        "badge_mod_bg": "#FEF3C7",
        "badge_mod_fg": "#78350F",
        "badge_add_bg": "#DCFCE7",
        "badge_add_fg": "#14532D",
        "badge_del_bg": "#FEE2E2",
        "badge_del_fg": "#7F1D1D",
        "badge_untracked_bg": "#E0E7FF",
        "badge_untracked_fg": "#1E1B4B",
        "badge_delta_bg": "#DBEAFE",
        "badge_delta_fg": "#1E3A8A",
        "banner_bg": "#EFF6FF",
        "banner_fg": "#1E3A8A",
        "bar_track_bg": "#E2E8F0",
        "bar_fill_bg": "#1D4ED8",
    },
    "dark": {
        "page_bg": "#0F172A",
        "body_fg": "#F8FAFC",
        "muted_fg": "#CBD5E1",
        "border": "#334155",
        "surface_bg": "#1E293B",
        "surface_fg": "#F8FAFC",
        "surface_muted_fg": "#CBD5E1",
        "lineno_bg": "#1E293B",
        "lineno_fg": "#CBD5E1",
        "hunk_bg": "#0C4A6E",
        "hunk_fg": "#F0F9FF",
        "hunk_lineno_bg": "#082F49",
        "hunk_lineno_fg": "#E0F2FE",
        "add_bg": "#052E16",
        "add_fg": "#DCFCE7",
        "add_lineno_bg": "#14532D",
        "add_lineno_fg": "#F0FDF4",
        "del_bg": "#450A0A",
        "del_fg": "#FEE2E2",
        "del_lineno_bg": "#7F1D1D",
        "del_lineno_fg": "#FEF2F2",
        "badge_mod_bg": "#451A03",
        "badge_mod_fg": "#FEF3C7",
        "badge_add_bg": "#052E16",
        "badge_add_fg": "#DCFCE7",
        "badge_del_bg": "#450A0A",
        "badge_del_fg": "#FEE2E2",
        "badge_untracked_bg": "#1E1B4B",
        "badge_untracked_fg": "#E0E7FF",
        "badge_delta_bg": "#172554",
        "badge_delta_fg": "#DBEAFE",
        "banner_bg": "#172554",
        "banner_fg": "#EFF6FF",
        "bar_track_bg": "#1E293B",
        "bar_fill_bg": "#38BDF8",
    },
}


# ============================================================================
# 1. Security, Link / Reparse-Point Defense & Subprocess Helpers
# ============================================================================


def is_reparse_or_symlink(entry_or_path) -> bool:
    """Detect POSIX symlinks as well as Windows reparse points / junctions."""
    try:
        if isinstance(entry_or_path, os.DirEntry) or (
            not isinstance(entry_or_path, (str, bytes, os.PathLike))
            and hasattr(entry_or_path, "stat")
        ):
            if hasattr(entry_or_path, "is_symlink") and entry_or_path.is_symlink():
                return True
            st = entry_or_path.stat(follow_symlinks=False)
        else:
            st = os.lstat(os.fspath(entry_or_path))

        mode = getattr(st, "st_mode", 0)
        if mode and stat.S_ISLNK(mode):
            return True
        if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            return True
        if getattr(st, "st_reparse_tag", 0) != 0:
            return True
        return False
    except OSError:
        try:
            raw_path = (
                entry_or_path.path
                if isinstance(entry_or_path, os.DirEntry)
                else os.fspath(entry_or_path)
            )
            return os.path.islink(raw_path)
        except (OSError, TypeError):
            return False


def _build_subprocess_kwargs(timeout: float) -> dict:
    """Build subprocess.run kwargs with CREATE_NO_WINDOW strictly when os.name == 'nt'."""
    kwargs = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "stdin": subprocess.DEVNULL,
        "timeout": timeout,
        "check": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    return kwargs


def _run_git_bytes(args: list, timeout: float) -> subprocess.CompletedProcess | None:
    """Execute git command safely without console flicker; return None on OS/timeout error."""
    try:
        return subprocess.run(args, **_build_subprocess_kwargs(timeout))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _decode_text_bytes(raw: bytes) -> str | None:
    """Decode non-binary text bytes using UTF-8 first, then CP949 fallback."""
    if b"\x00" in raw[:BINARY_SNIFF_BYTES]:
        return None
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _read_text_file_checked(
    file_path: Path, max_bytes: int, cancel_event=None
) -> tuple[str | None, str | None, bool, int]:
    """Read file safely, returning (text_or_none, sha256_or_none, is_binary, size)."""
    if is_reparse_or_symlink(file_path):
        return (None, None, True, 0)
    try:
        st = os.lstat(file_path)
        if not stat.S_ISREG(st.st_mode):
            return (None, None, True, 0)
        size = st.st_size
        hasher = hashlib.sha256()
        chunks = []
        collected = 0
        is_binary = False
        with open(file_path, "rb") as fh:
            first = True
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise CancelledError
                buf = fh.read(65536)
                if not buf:
                    break
                if first:
                    first = False
                    if b"\x00" in buf[:BINARY_SNIFF_BYTES]:
                        is_binary = True
                hasher.update(buf)
                if not is_binary and size <= max_bytes:
                    chunks.append(buf)
                    collected += len(buf)
        sha_hex = hasher.hexdigest()
        if is_binary:
            return (None, sha_hex, True, size)
        if size > max_bytes:
            return (None, sha_hex, False, size)
        raw = b"".join(chunks)
        text = _decode_text_bytes(raw)
        if text is None:
            return (None, sha_hex, True, size)
        return (text, sha_hex, False, size)
    except OSError:
        return (None, None, True, 0)


def _sha256_file(file_path: Path) -> str | None:
    """Compute SHA-256 hex digest of a regular non-symlink file."""
    if is_reparse_or_symlink(file_path):
        return None
    try:
        st = os.lstat(file_path)
        if not stat.S_ISREG(st.st_mode):
            return None
        hasher = hashlib.sha256()
        with open(file_path, "rb") as fh:
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()
    except OSError:
        return None


def _format_bytes(num_bytes: int) -> str:
    """Format byte count into human-readable string."""
    val = float(max(0, int(num_bytes)))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(val)} B"
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} TB"


def srgb_relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance for a #RRGGBB color string."""
    clean = hex_color.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(ch * 2 for ch in clean)
    if len(clean) != 6:
        raise ValueError(f"Invalid hex color: {hex_color!r}")
    r = int(clean[0:2], 16) / 255.0
    g = int(clean[2:4], 16) / 255.0
    b = int(clean[4:6], 16) / 255.0

    def _lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute WCAG 2.1 contrast ratio (>= 1.0) between two #RRGGBB colors."""
    lum1 = srgb_relative_luminance(fg_hex)
    lum2 = srgb_relative_luminance(bg_hex)
    bright = max(lum1, lum2)
    dark = min(lum1, lum2)
    return (bright + 0.05) / (dark + 0.05)


# ============================================================================
# 2. Engine A — Git Working-Tree Change Detector
# ============================================================================


def _resolve_existing_or_parent(path_like) -> Path | None:
    """Resolve an existing path, or resolve its parent when leaf does not exist."""
    try:
        raw = Path(os.path.abspath(os.fspath(path_like)))
        if raw.exists():
            return raw.resolve()
        if raw.parent.exists():
            return raw.parent.resolve() / raw.name
        return None
    except OSError:
        return None


def find_git_repo_root(path) -> Path | None:
    """Walk upward to locate the nearest `.git` directory or `.git` file (worktree/submodule)."""
    resolved = _resolve_existing_or_parent(path)
    if resolved is None:
        return None

    start = resolved
    try:
        if not start.exists() or not start.is_dir():
            start = start.parent
    except OSError:
        return None

    for candidate in (start, *start.parents):
        git_entry = candidate / ".git"
        try:
            if not os.path.lexists(git_entry):
                continue
            if is_reparse_or_symlink(git_entry):
                continue
            if git_entry.is_dir() or git_entry.is_file():
                return candidate
        except OSError:
            continue
    return None


def _map_git_xy_to_badge(x: str, y: str) -> str | None:
    """Normalize 2-character git porcelain status XY into PyQuadDir badge code."""
    xy = x + y
    if xy == "??":
        return "?"
    if xy in ("!!", "  ", ""):
        return None
    if y == "D" or (x == "D" and y == " "):
        return "D"
    if "R" in (x, y) or "C" in (x, y):
        return "R"
    if x == "A" or y == "A":
        return "A"
    return "M"


def _parse_git_porcelain_z(raw_stdout: bytes) -> list[dict]:
    """Parse `git status --porcelain=v1 -z -uall` NUL-delimited UTF-8 byte stream.

    Note on Git porcelain v1 `-z` format:
    - Normal entries: `XY <path>\\0`
    - Rename / Copy (`R` or `C` in X or Y): `XY <new_path>\\0<orig_path>\\0`
    """
    if not raw_stdout:
        return []
    tokens = raw_stdout.split(b"\x00")
    parsed = []
    idx = 0
    total_tokens = len(tokens)

    while idx < total_tokens:
        tok = tokens[idx]
        if not tok:
            idx += 1
            continue
        if len(tok) < 4 or tok[2:3] != b" ":
            idx += 1
            continue

        x = chr(tok[0])
        y = chr(tok[1])
        path_bytes = tok[3:]
        rel_posix = path_bytes.decode("utf-8", errors="surrogateescape")
        orig_posix = None

        if "R" in (x, y) or "C" in (x, y):
            if idx + 1 < total_tokens and tokens[idx + 1]:
                orig_posix = tokens[idx + 1].decode("utf-8", errors="surrogateescape")
            idx += 2
        else:
            idx += 1

        badge = _map_git_xy_to_badge(x, y)
        if badge is None:
            continue

        parsed.append(
            {
                "x": x,
                "y": y,
                "status": badge,
                "repo_rel_posix": rel_posix.rstrip("/"),
                "orig_repo_rel_posix": orig_posix.rstrip("/") if orig_posix else None,
            }
        )
    return parsed


def _aggregate_changes_for_target(
    items_by_rel_posix: dict[str, str],
) -> tuple[dict[str, str], dict[str, int], dict[str, str], list[dict[str, str]]]:
    """Build direct_file_badges, direct_folder_counts, direct_folder_badges, changed_rel_paths."""
    direct_file_badges: dict[str, str] = {}
    direct_folder_counts: dict[str, int] = {}
    changed_rel_paths: list[dict[str, str]] = []

    for rel_posix in sorted(items_by_rel_posix.keys()):
        badge = items_by_rel_posix[rel_posix]
        parts = [p for p in rel_posix.split("/") if p]
        if not parts:
            continue
        basename = parts[-1]
        changed_rel_paths.append(
            {
                "status": badge,
                "rel_path": rel_posix,
                "name": basename,
            }
        )
        if len(parts) == 1:
            direct_file_badges[basename] = badge
        else:
            top_folder = parts[0]
            direct_folder_counts[top_folder] = direct_folder_counts.get(top_folder, 0) + 1

    direct_folder_badges = {
        folder: f"Δ {count}"
        for folder, count in sorted(direct_folder_counts.items())
        if count > 0
    }
    return (
        direct_file_badges,
        direct_folder_counts,
        direct_folder_badges,
        changed_rel_paths,
    )


def scan_git_working_tree_changes(dir_path, timeout: float = 4.0) -> dict | None:
    """Scan Git working tree changes under `dir_path` with folder bubble-up badges."""
    try:
        raw_dir = Path(dir_path)
        if is_reparse_or_symlink(raw_dir) or not raw_dir.is_dir():
            return None
        target_dir = raw_dir.resolve()
    except OSError:
        return None

    repo_root = find_git_repo_root(target_dir)
    if repo_root is None:
        return None

    try:
        target_rel = target_dir.relative_to(repo_root)
    except ValueError:
        return None

    proc = _run_git_bytes(
        ["git", "-C", str(repo_root), "status", "--porcelain=v1", "-z", "-uall"],
        timeout=timeout,
    )
    if proc is None or proc.returncode != 0:
        return None

    entries = _parse_git_porcelain_z(proc.stdout)
    target_prefix = "" if target_rel == Path(".") else target_rel.as_posix().rstrip("/") + "/"
    items_by_rel: dict[str, str] = {}

    for item in entries:
        repo_rel = item["repo_rel_posix"]
        badge = item["status"]
        repo_parts = [p for p in repo_rel.split("/") if p]
        if not repo_parts:
            continue

        # Exclude untracked files inside heavy generated directories
        if badge == "?" and any(seg in HEAVY_GENERATED_DIRS for seg in repo_parts):
            continue

        if target_prefix:
            if not repo_rel.startswith(target_prefix):
                continue
            sub_rel = repo_rel[len(target_prefix) :]
        else:
            sub_rel = repo_rel

        if not sub_rel:
            continue
        items_by_rel[sub_rel] = badge

    (
        direct_file_badges,
        direct_folder_counts,
        direct_folder_badges,
        changed_rel_paths,
    ) = _aggregate_changes_for_target(items_by_rel)

    return {
        "engine": "git",
        "repo_root": str(repo_root),
        "target_dir": str(target_dir),
        "direct_file_badges": direct_file_badges,
        "direct_folder_counts": direct_folder_counts,
        "direct_folder_badges": direct_folder_badges,
        "changed_rel_paths": changed_rel_paths,
        "total_changed": len(changed_rel_paths),
    }


def get_git_head_text(
    file_path, timeout: float = 3.0
) -> tuple[str | None, str | None, str]:
    """Read `HEAD:<rel_posix>` text & SHA-256 for a file inside a Git repository."""
    resolved = _resolve_existing_or_parent(file_path)
    if resolved is None:
        return (None, None, "INVALID_PATH")

    repo_root = find_git_repo_root(resolved)
    if repo_root is None:
        return (None, None, "NOT_IN_GIT")

    try:
        rel_posix = resolved.relative_to(repo_root).as_posix()
    except ValueError:
        return (None, None, "NOT_IN_GIT")

    proc = _run_git_bytes(
        ["git", "-C", str(repo_root), "show", f"HEAD:{rel_posix}"],
        timeout=timeout,
    )
    if proc is None:
        return (None, None, "GIT_ERROR")
    if proc.returncode != 0:
        return (None, None, "A_OR_UNTRACKED")

    raw = proc.stdout
    sha_hex = hashlib.sha256(raw).hexdigest()
    text = _decode_text_bytes(raw)
    if text is None:
        return (None, sha_hex, "BINARY")
    return (text, sha_hex, "OK")


# ============================================================================
# 3. Engine B — Out-of-Tree Baseline Snapshot Store (`SnapshotStore`)
# ============================================================================


class SnapshotStore:
    """Isolated directory baseline snapshot store.

    Never writes hidden files inside user target directories and never creates
    `storage_dir` on disk until `save_snapshot` is explicitly invoked.
    """

    def __init__(self, storage_dir: str | Path) -> None:
        self.storage_dir = Path(storage_dir)

    @staticmethod
    def normalize_dir_key(dir_path: str | Path) -> str:
        """Compute OS-normalized absolute path string."""
        return os.path.normcase(os.path.abspath(os.fspath(dir_path)))

    @classmethod
    def key_hash_for_dir(cls, dir_path: str | Path) -> str:
        """Compute SHA-256 filename stem for normalized directory key."""
        norm_key = cls.normalize_dir_key(dir_path)
        return hashlib.sha256(norm_key.encode("utf-8")).hexdigest()

    def _snapshot_path(self, dir_path: str | Path) -> Path:
        return self.storage_dir / f"{self.key_hash_for_dir(dir_path)}.json"

    def _ensure_storage_outside_target(self, target_dir: str | Path) -> None:
        target_norm = self.normalize_dir_key(target_dir)
        store_norm = self.normalize_dir_key(self.storage_dir)
        sep = os.path.sep
        target_prefix = target_norm if target_norm.endswith(sep) else target_norm + sep
        if store_norm == target_norm or store_norm.startswith(target_prefix):
            raise ValueError(
                "SnapshotStore storage_dir must be isolated outside target directory."
            )

    def has_snapshot(self, dir_path: str | Path) -> bool:
        """Return True if a baseline snapshot exists for exact `dir_path`."""
        if not self.storage_dir.is_dir():
            return False
        return self._snapshot_path(dir_path).is_file()

    def find_covering_snapshot_dir(self, path: str | Path) -> Path | None:
        """Find `path` itself or the nearest ancestor directory that has a saved snapshot."""
        if not self.storage_dir.is_dir():
            return None
        abs_path = Path(os.path.abspath(os.fspath(path)))
        start = abs_path.parent if abs_path.is_file() else abs_path
        for candidate in (start, *start.parents):
            if self.has_snapshot(candidate):
                return candidate
        return None

    def _load_raw_snapshot(self, dir_path: str | Path) -> dict | None:
        if not self.storage_dir.is_dir():
            return None
        snap_file = self._snapshot_path(dir_path)
        if not snap_file.is_file():
            return None
        try:
            with open(snap_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict) or "files" not in data:
                return None
            return data
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def get_snapshot_meta(self, dir_path: str | Path) -> dict | None:
        """Return snapshot metadata without decompressing baseline file contents."""
        data = self._load_raw_snapshot(dir_path)
        if data is None:
            return None
        return {
            "root_path": data.get("root_path"),
            "norm_key": data.get("norm_key"),
            "key_hash": data.get("key_hash"),
            "created_at": data.get("created_at"),
            "created_ts": data.get("created_ts"),
            "file_count": data.get("file_count", len(data.get("files", {}))),
            "total_bytes": data.get("total_bytes", 0),
            "truncated": bool(data.get("truncated", False)),
            "snapshot_file": str(self._snapshot_path(dir_path)),
        }

    def _walk_safe_files(
        self, root_dir: Path, max_files: int | None = None, cancel_event=None
    ) -> tuple[list[tuple[str, Path, os.stat_result]], bool]:
        """Safely enumerate regular files under `root_dir` skipping symlinks/reparse points."""
        collected: list[tuple[str, Path, os.stat_result]] = []
        truncated = False
        stack: list[tuple[Path, str]] = [(root_dir, "")]

        while stack:
            curr_dir, rel_prefix = stack.pop()
            try:
                with os.scandir(curr_dir) as it:
                    entries = list(it)
            except OSError:
                continue

            entries.sort(key=lambda e: e.name)
            subdirs: list[tuple[Path, str]] = []

            for entry in entries:
                if cancel_event is not None and cancel_event.is_set():
                    raise CancelledError
                if is_reparse_or_symlink(entry):
                    continue
                name = entry.name
                rel_posix = f"{rel_prefix}/{name}" if rel_prefix else name
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue

                if stat.S_ISDIR(st.st_mode):
                    if name in SNAPSHOT_IGNORED_DIRS:
                        continue
                    subdirs.append((Path(entry.path), rel_posix))
                elif stat.S_ISREG(st.st_mode):
                    if max_files is not None and len(collected) >= max_files:
                        truncated = True
                        return (collected, truncated)
                    collected.append((rel_posix, Path(entry.path), st))

            for sub_item in reversed(subdirs):
                stack.append(sub_item)

        return (collected, truncated)

    def save_snapshot(
        self,
        dir_path: str | Path,
        max_files: int = 5000,
        max_text_bytes: int = 524288,
        *, cancel_event=None, progress=None,
    ) -> dict:
        """Capture baseline snapshot atomically inside `self.storage_dir`."""
        raw_dir = Path(os.path.abspath(os.fspath(dir_path)))
        if is_reparse_or_symlink(raw_dir) or not raw_dir.is_dir():
            raise ValueError(f"Target directory is invalid or a symlink/reparse point: {dir_path}")
        self._ensure_storage_outside_target(raw_dir)

        walked, truncated = self._walk_safe_files(raw_dir, max_files=max_files, cancel_event=cancel_event)
        files_map: dict[str, dict] = {}
        total_bytes = 0

        for index, (rel_posix, full_path, st) in enumerate(walked, 1):
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError
            if progress and (index == 1 or index % 64 == 0 or index == len(walked)):
                progress(index, len(walked))
            text, sha_hex, is_binary, size = _read_text_file_checked(
                full_path, max_bytes=max_text_bytes, cancel_event=cancel_event
            )
            if sha_hex is None:
                continue
            total_bytes += size
            text_b64 = None
            if not is_binary and text is not None:
                compressed = zlib.compress(text.encode("utf-8"), level=6)
                text_b64 = base64.b64encode(compressed).decode("ascii")

            files_map[rel_posix] = {
                "size": size,
                "mtime_ns": st.st_mtime_ns,
                "sha256": sha_hex,
                "is_binary": is_binary,
                "text_b64": text_b64,
            }

        now_ts = time.time()
        created_at = (
            datetime.datetime.fromtimestamp(now_ts, tz=datetime.timezone.utc)
            .astimezone()
            .isoformat(timespec="seconds")
        )
        norm_key = self.normalize_dir_key(raw_dir)
        key_hash = self.key_hash_for_dir(raw_dir)

        payload = {
            "version": 1,
            "root_path": str(raw_dir),
            "norm_key": norm_key,
            "key_hash": key_hash,
            "created_at": created_at,
            "created_ts": now_ts,
            "file_count": len(files_map),
            "total_bytes": total_bytes,
            "truncated": truncated,
            "files": files_map,
        }

        self.storage_dir.mkdir(parents=True, exist_ok=True)
        final_path = self._snapshot_path(raw_dir)
        tmp_name = (
            f".{key_hash}.{os.getpid()}.{threading.get_ident()}.{time.time_ns()}.tmp"
        )
        tmp_path = self.storage_dir / tmp_name

        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
                fh.flush()
                os.fsync(fh.fileno())
            if cancel_event is not None and cancel_event.is_set():
                raise CancelledError
            os.replace(tmp_path, final_path)
        except Exception:
            try:
                if tmp_path.exists():
                    os.unlink(tmp_path)
            except OSError:
                pass
            raise

        return {
            "root_path": str(raw_dir),
            "norm_key": norm_key,
            "key_hash": key_hash,
            "created_at": created_at,
            "created_ts": now_ts,
            "file_count": len(files_map),
            "total_bytes": total_bytes,
            "truncated": truncated,
            "snapshot_file": str(final_path),
        }

    def delete_snapshot(self, dir_path: str | Path) -> bool:
        """Delete the stored snapshot for `dir_path` if present."""
        if not self.storage_dir.is_dir():
            return False
        snap_file = self._snapshot_path(dir_path)
        try:
            if snap_file.is_file():
                snap_file.unlink()
                return True
            return False
        except OSError:
            return False

    def _subpath_posix_from_covering(
        self, covering_dir: Path, target_path: Path
    ) -> str | None:
        cov_abs = Path(os.path.abspath(os.fspath(covering_dir)))
        tgt_abs = Path(os.path.abspath(os.fspath(target_path)))
        if self.normalize_dir_key(cov_abs) == self.normalize_dir_key(tgt_abs):
            return ""
        try:
            return tgt_abs.relative_to(cov_abs).as_posix()
        except ValueError:
            cov_norm = self.normalize_dir_key(cov_abs).rstrip(os.path.sep) + os.path.sep
            tgt_norm = self.normalize_dir_key(tgt_abs)
            if not tgt_norm.startswith(cov_norm):
                return None
            tail = os.path.abspath(os.fspath(target_path))[len(cov_norm) :]
            return tail.replace("\\", "/").strip("/")

    def compare_directory(
        self, dir_path: str | Path, verify_hash_on_same_mtime: bool = True
    ) -> dict | None:
        """Compare `dir_path` against its covering snapshot using the unified radar schema."""
        raw_dir = Path(os.path.abspath(os.fspath(dir_path)))
        if is_reparse_or_symlink(raw_dir) or not raw_dir.is_dir():
            return None

        covering_dir = self.find_covering_snapshot_dir(raw_dir)
        if covering_dir is None:
            return None

        snap_data = self._load_raw_snapshot(covering_dir)
        if snap_data is None:
            return None

        sub_rel = self._subpath_posix_from_covering(covering_dir, raw_dir)
        if sub_rel is None:
            return None

        all_snap_files: dict[str, dict] = snap_data.get("files", {})
        if sub_rel == "":
            baseline_files = dict(all_snap_files)
        else:
            prefix = sub_rel + "/"
            baseline_files = {
                rel_k[len(prefix) :]: meta
                for rel_k, meta in all_snap_files.items()
                if rel_k.startswith(prefix) and rel_k[len(prefix) :]
            }

        walked, _ = self._walk_safe_files(raw_dir, max_files=None)
        current_map: dict[str, tuple[Path, os.stat_result]] = {
            rel_posix: (full_p, st) for rel_posix, full_p, st in walked
        }

        items_by_rel: dict[str, str] = {}

        for rel_posix, (full_p, st) in current_map.items():
            base_entry = baseline_files.get(rel_posix)
            if base_entry is None:
                items_by_rel[rel_posix] = "+"
                continue

            same_size_mtime = (
                st.st_size == base_entry.get("size")
                and st.st_mtime_ns == base_entry.get("mtime_ns")
            )
            if same_size_mtime and not verify_hash_on_same_mtime:
                continue

            cur_sha = _sha256_file(full_p)
            if cur_sha is None or cur_sha != base_entry.get("sha256"):
                items_by_rel[rel_posix] = "M"

        for rel_posix in baseline_files:
            if rel_posix not in current_map:
                items_by_rel[rel_posix] = "D"

        (
            direct_file_badges,
            direct_folder_counts,
            direct_folder_badges,
            changed_rel_paths,
        ) = _aggregate_changes_for_target(items_by_rel)

        return {
            "engine": "snapshot",
            "repo_root": str(covering_dir.resolve()),
            "target_dir": str(raw_dir.resolve()),
            "snapshot_created_at": snap_data.get("created_at", ""),
            "direct_file_badges": direct_file_badges,
            "direct_folder_counts": direct_folder_counts,
            "direct_folder_badges": direct_folder_badges,
            "changed_rel_paths": changed_rel_paths,
            "total_changed": len(changed_rel_paths),
        }

    def get_baseline_text(self, file_path: str | Path) -> dict | None:
        """Restore stored baseline text & SHA-256 metadata for `file_path`."""
        abs_file = Path(os.path.abspath(os.fspath(file_path)))
        covering_dir = self.find_covering_snapshot_dir(abs_file.parent)
        if covering_dir is None:
            return None

        snap_data = self._load_raw_snapshot(covering_dir)
        if snap_data is None:
            return None

        rel_posix = self._subpath_posix_from_covering(covering_dir, abs_file)
        if not rel_posix:
            return None

        files_map: dict[str, dict] = snap_data.get("files", {})
        entry = files_map.get(rel_posix)
        if entry is None and os.name == "nt":
            lowered = rel_posix.lower()
            for cand_k, cand_v in files_map.items():
                if cand_k.lower() == lowered:
                    entry = cand_v
                    break

        created_at = snap_data.get("created_at", "")
        exists_now = not is_reparse_or_symlink(abs_file) and abs_file.is_file()

        if entry is None:
            if not exists_now:
                return None
            return {
                "text": None,
                "sha256": None,
                "created_at": created_at,
                "status": "+",
                "is_binary": False,
            }

        restored_text = None
        text_b64 = entry.get("text_b64")
        if text_b64:
            try:
                compressed = base64.b64decode(text_b64.encode("ascii"))
                restored_text = zlib.decompress(compressed).decode("utf-8")
            except (ValueError, zlib.error, UnicodeDecodeError):
                restored_text = None

        base_sha = entry.get("sha256")
        if not exists_now:
            status = "D"
        else:
            cur_sha = _sha256_file(abs_file)
            status = "UNCHANGED" if cur_sha == base_sha else "M"

        return {
            "text": restored_text,
            "sha256": base_sha,
            "created_at": created_at,
            "status": status,
            "is_binary": bool(entry.get("is_binary", False)),
        }


# ============================================================================
# 4. Unified Change Radar & File Line-Level Diff Engine + Qt 6 HTML Renderer
# ============================================================================


def scan_directory_change_radar(
    dir_path,
    snapshot_store: SnapshotStore | None = None,
    prefer_snapshot: bool = False,
) -> dict | None:
    """Select or combine Snapshot and Git change radar results for `dir_path`."""
    covering_snap = (
        snapshot_store.find_covering_snapshot_dir(dir_path)
        if snapshot_store is not None
        else None
    )
    has_snap = covering_snap is not None
    git_root = find_git_repo_root(dir_path)
    has_git = git_root is not None

    if has_snap and (prefer_snapshot or not has_git):
        snap_res = snapshot_store.compare_directory(dir_path)
        if snap_res is not None:
            snap_res["has_snapshot"] = True
            snap_res["has_git"] = has_git
            return snap_res

    if has_git:
        git_res = scan_git_working_tree_changes(dir_path)
        if git_res is not None:
            git_res["has_snapshot"] = has_snap
            git_res["has_git"] = True
            if has_snap and snapshot_store is not None:
                snap_alt = snapshot_store.compare_directory(dir_path)
                if snap_alt is not None:
                    git_res["snapshot_summary"] = {
                        "total_changed": snap_alt["total_changed"],
                        "snapshot_created_at": snap_alt.get("snapshot_created_at", ""),
                    }
            return git_res

    if has_snap and snapshot_store is not None:
        snap_res = snapshot_store.compare_directory(dir_path)
        if snap_res is not None:
            snap_res["has_snapshot"] = True
            snap_res["has_git"] = False
            return snap_res

    return None


def _build_structured_diff(
    old_lines: list[str],
    new_lines: list[str],
    old_label: str,
    new_label: str,
    context_lines: int,
) -> tuple[int, int, list[dict], list[dict], str]:
    """Compute hunks, structured line items, added/removed counts, and unified diff text."""
    ctx = max(0, int(context_lines))
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    grouped = list(matcher.get_grouped_opcodes(ctx))

    hunks: list[dict] = []
    flat_lines: list[dict] = []
    added_count = 0
    removed_count = 0

    for group in grouped:
        if not group:
            continue
        first_tag, i1, _, j1, _ = group[0]
        _, _, i2, _, j2 = group[-1]
        old_count = i2 - i1
        new_count = j2 - j1
        old_start = i1 + 1 if old_count > 0 else i1
        new_start = j1 + 1 if new_count > 0 else j1
        header = f"@@ -{old_start},{old_count} +{new_start},{new_count} @@"

        hunk_lines: list[dict] = []
        header_entry = {
            "kind": "hunk",
            "old_lineno": None,
            "new_lineno": None,
            "prefix": "@@",
            "text": header,
        }
        flat_lines.append(header_entry)

        for tag, a0, a1, b0, b1 in group:
            if tag == "equal":
                for offset in range(a1 - a0):
                    item = {
                        "kind": "ctx",
                        "old_lineno": a0 + offset + 1,
                        "new_lineno": b0 + offset + 1,
                        "prefix": " ",
                        "text": old_lines[a0 + offset],
                    }
                    hunk_lines.append(item)
                    flat_lines.append(item)
            else:
                if tag in ("replace", "delete"):
                    for idx_a in range(a0, a1):
                        removed_count += 1
                        item = {
                            "kind": "del",
                            "old_lineno": idx_a + 1,
                            "new_lineno": None,
                            "prefix": "-",
                            "text": old_lines[idx_a],
                        }
                        hunk_lines.append(item)
                        flat_lines.append(item)
                if tag in ("replace", "insert"):
                    for idx_b in range(b0, b1):
                        added_count += 1
                        item = {
                            "kind": "add",
                            "old_lineno": None,
                            "new_lineno": idx_b + 1,
                            "prefix": "+",
                            "text": new_lines[idx_b],
                        }
                        hunk_lines.append(item)
                        flat_lines.append(item)

        hunks.append(
            {
                "header": header,
                "old_start": old_start,
                "old_count": old_count,
                "new_start": new_start,
                "new_count": new_count,
                "lines": hunk_lines,
            }
        )

    unified_iter = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=old_label,
        tofile=new_label,
        n=ctx,
        lineterm="",
    )
    unified_text = "\n".join(unified_iter)
    return (added_count, removed_count, hunks, flat_lines, unified_text)


def _lookup_git_file_status(repo_root: Path, rel_posix: str, timeout: float = 3.0) -> dict | None:
    """Find porcelain status entry (including rename origin) for a single repo-relative file."""
    proc = _run_git_bytes(
        ["git", "-C", str(repo_root), "status", "--porcelain=v1", "-z", "-uall"],
        timeout=timeout,
    )
    if proc is None or proc.returncode != 0:
        return None
    for item in _parse_git_porcelain_z(proc.stdout):
        if item["repo_rel_posix"] == rel_posix:
            return item
    return None


def compute_file_diff_bundle(
    file_path,
    snapshot_store: SnapshotStore | None = None,
    prefer_snapshot: bool = False,
    context_lines: int = 3,
) -> dict | None:
    """Compute line-level unified diff bundle for a changed or newly added text file."""
    abs_path = Path(os.path.abspath(os.fspath(file_path)))
    if is_reparse_or_symlink(abs_path):
        return None

    exists_now = abs_path.is_file()
    new_text: str | None = None
    sha_after: str | None = None

    if exists_now:
        new_text, sha_after, is_bin, size = _read_text_file_checked(
            abs_path, max_bytes=MAX_DIFF_FILE_BYTES
        )
        if is_bin or new_text is None or size > MAX_DIFF_FILE_BYTES:
            return None

    covering_snap = (
        snapshot_store.find_covering_snapshot_dir(abs_path.parent)
        if snapshot_store is not None
        else None
    )
    has_snap = covering_snap is not None
    git_root = find_git_repo_root(abs_path)
    has_git = git_root is not None

    use_snapshot = has_snap and (prefer_snapshot or not has_git)

    old_text: str | None = None
    sha_before: str | None = None
    status_code: str = "M"
    old_label: str = ""
    new_label: str = ""
    source_name: str = ""

    if use_snapshot and snapshot_store is not None:
        source_name = "snapshot"
        base_info = snapshot_store.get_baseline_text(abs_path)
        if base_info is None or base_info.get("is_binary"):
            return None

        snap_status = base_info.get("status")
        created_at = base_info.get("created_at", "")
        if snap_status == "+":
            if not exists_now or new_text is None:
                return None
            old_text = ""
            sha_before = None
            status_code = "+"
            old_label = f"{abs_path.name} (스냅샷 이전 없음)"
            new_label = f"{abs_path.name} (신규 추가)"
        elif snap_status == "D":
            if base_info.get("text") is None:
                return None
            old_text = base_info["text"]
            new_text = ""
            sha_before = base_info.get("sha256")
            sha_after = None
            status_code = "D"
            old_label = f"{abs_path.name} (스냅샷 {created_at})"
            new_label = f"{abs_path.name} (삭제됨)"
        elif snap_status == "M":
            if not exists_now or new_text is None or base_info.get("text") is None:
                return None
            old_text = base_info["text"]
            sha_before = base_info.get("sha256")
            status_code = "M"
            old_label = f"{abs_path.name} (스냅샷 {created_at})"
            new_label = f"{abs_path.name} (현재 작업본)"
        else:
            return None

    elif has_git and git_root is not None:
        source_name = "git"
        resolved = _resolve_existing_or_parent(abs_path)
        if resolved is None:
            return None
        try:
            rel_posix = resolved.relative_to(git_root).as_posix()
        except ValueError:
            return None

        head_text, head_sha, hint = get_git_head_text(abs_path)
        if hint == "BINARY":
            return None

        if hint == "A_OR_UNTRACKED":
            if not exists_now or new_text is None:
                return None
            st_item = _lookup_git_file_status(git_root, rel_posix)
            if st_item is None:
                return None
            status_code = st_item["status"]
            orig_rel = st_item.get("orig_repo_rel_posix")

            if status_code == "R" and orig_rel:
                orig_text, orig_sha, orig_hint = get_git_head_text(git_root / orig_rel)
                if orig_hint == "BINARY":
                    return None
                old_text = orig_text or ""
                sha_before = orig_sha
                old_label = f"a/{orig_rel} (HEAD)"
                new_label = f"b/{rel_posix} (이름 변경)"
            else:
                if status_code not in ("?", "A", "R", "M"):
                    status_code = "?"
                old_text = ""
                sha_before = None
                old_label = "/dev/null (신규/미추적)"
                new_label = f"b/{rel_posix}"
        elif hint == "OK":
            old_text = head_text or ""
            sha_before = head_sha
            if not exists_now:
                new_text = ""
                sha_after = None
                status_code = "D"
                old_label = f"a/{rel_posix} (HEAD)"
                new_label = "/dev/null (삭제됨)"
            else:
                if sha_before == sha_after or old_text == new_text:
                    return None
                status_code = "M"
                old_label = f"a/{rel_posix} (HEAD)"
                new_label = f"b/{rel_posix} (Working Tree)"
        else:
            return None
    else:
        return None

    if old_text is None or new_text is None:
        return None

    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()

    if old_lines == new_lines and status_code not in ("?", "A", "+", "R"):
        return None

    added_lines, removed_lines, hunks, flat_lines, unified_text = _build_structured_diff(
        old_lines=old_lines,
        new_lines=new_lines,
        old_label=old_label,
        new_label=new_label,
        context_lines=context_lines,
    )

    if not unified_text and status_code in ("?", "A", "+", "R"):
        unified_text = f"--- {old_label}\n+++ {new_label}\n(내용 변경 없음 / 빈 파일)"

    return {
        "file_path": str(abs_path),
        "file_name": abs_path.name,
        "source": source_name,
        "status": status_code,
        "old_label": old_label,
        "new_label": new_label,
        "sha_before": sha_before,
        "sha_after": sha_after,
        "added_lines": added_lines,
        "removed_lines": removed_lines,
        "hunks": hunks,
        "lines": flat_lines,
        "unified_diff_text": unified_text,
    }


def _badge_colors_for_status(status: str, pal: dict) -> tuple[str, str]:
    """Return (bg_hex, fg_hex) from palette for a status badge."""
    if status in ("+", "A"):
        return (pal["badge_add_bg"], pal["badge_add_fg"])
    if status == "D":
        return (pal["badge_del_bg"], pal["badge_del_fg"])
    if status in ("?", "R"):
        return (pal["badge_untracked_bg"], pal["badge_untracked_fg"])
    if status.startswith("Δ"):
        return (pal["badge_delta_bg"], pal["badge_delta_fg"])
    return (pal["badge_mod_bg"], pal["badge_mod_fg"])


def render_unified_diff_html(
    diff_bundle: dict, dark_mode: bool = False, max_lines: int = 600
) -> str:
    """Render unified diff bundle as Qt 6 QTextBrowser-compatible table HTML."""
    pal = DIFF_XRAY_PALETTES["dark" if dark_mode else "light"]
    if not diff_bundle:
        return (
            f'<table width="100%" cellspacing="0" cellpadding="8" '
            f'style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'font-family: {FONT_STACK}; font-size: 12px;">'
            f'<tr><td style="background-color: {pal["page_bg"]}; color: {pal["muted_fg"]};">'
            f"표시할 변경 내역이 없습니다.</td></tr></table>"
        )

    status = str(diff_bundle.get("status", "M"))
    source = str(diff_bundle.get("source", "")).upper()
    old_label = html.escape(str(diff_bundle.get("old_label", "")), quote=True)
    new_label = html.escape(str(diff_bundle.get("new_label", "")), quote=True)
    added = int(diff_bundle.get("added_lines", 0))
    removed = int(diff_bundle.get("removed_lines", 0))
    badge_bg, badge_fg = _badge_colors_for_status(status, pal)
    esc_status = html.escape(status, quote=True)
    esc_source = html.escape(source, quote=True)

    rows_html: list[str] = []
    all_lines: list[dict] = list(diff_bundle.get("lines", []))
    limit = max(1, int(max_lines))
    shown_lines = all_lines[:limit]

    if not shown_lines:
        rows_html.append(
            f"<tr>"
            f'<td colspan="3" style="background-color: {pal["page_bg"]}; '
            f'color: {pal["muted_fg"]}; padding: 6px 10px;">'
            f"(줄 단위 텍스트 변경 없음)</td></tr>"
        )

    for entry in shown_lines:
        kind = entry.get("kind", "ctx")
        old_no = entry.get("old_lineno")
        new_no = entry.get("new_lineno")
        prefix = str(entry.get("prefix", " "))
        raw_text = str(entry.get("text", "")).replace("\t", "    ")
        esc_text = html.escape(raw_text, quote=True)

        if kind == "hunk":
            rows_html.append(
                f"<tr>"
                f'<td colspan="2" align="right" width="76" '
                f'style="background-color: {pal["hunk_lineno_bg"]}; '
                f'color: {pal["hunk_lineno_fg"]}; padding: 3px 6px; font-weight: bold;">@@</td>'
                f'<td style="background-color: {pal["hunk_bg"]}; color: {pal["hunk_fg"]}; '
                f'padding: 3px 8px; font-weight: bold; white-space: pre-wrap;">{esc_text}</td>'
                f"</tr>"
            )
            continue

        if kind == "add":
            ln_bg, ln_fg = pal["add_lineno_bg"], pal["add_lineno_fg"]
            tx_bg, tx_fg = pal["add_bg"], pal["add_fg"]
        elif kind == "del":
            ln_bg, ln_fg = pal["del_lineno_bg"], pal["del_lineno_fg"]
            tx_bg, tx_fg = pal["del_bg"], pal["del_fg"]
        else:
            ln_bg, ln_fg = pal["lineno_bg"], pal["lineno_fg"]
            tx_bg, tx_fg = pal["page_bg"], pal["body_fg"]

        old_str = str(old_no) if old_no is not None else ""
        new_str = str(new_no) if new_no is not None else ""
        esc_prefix = html.escape(prefix, quote=True)

        rows_html.append(
            f"<tr>"
            f'<td width="38" align="right" style="background-color: {ln_bg}; '
            f'color: {ln_fg}; padding: 1px 5px;">{old_str}</td>'
            f'<td width="38" align="right" style="background-color: {ln_bg}; '
            f'color: {ln_fg}; padding: 1px 5px;">{new_str}</td>'
            f'<td style="background-color: {tx_bg}; color: {tx_fg}; '
            f'padding: 1px 8px; white-space: pre-wrap;">{esc_prefix} {esc_text}</td>'
            f"</tr>"
        )

    if len(all_lines) > limit:
        omitted = len(all_lines) - limit
        rows_html.append(
            f"<tr>"
            f'<td colspan="3" style="background-color: {pal["surface_bg"]}; '
            f'color: {pal["surface_fg"]}; padding: 6px 10px; font-weight: bold;">'
            f"... 총 {len(all_lines)}줄 중 {limit}줄 표시 ({omitted}줄 생략됨)</td>"
            f"</tr>"
        )

    header_table = (
        f'<table width="100%" cellspacing="0" cellpadding="6" '
        f'style="background-color: {pal["surface_bg"]}; color: {pal["surface_fg"]}; '
        f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
        f"<tr>"
        f'<td style="background-color: {pal["surface_bg"]}; color: {pal["surface_fg"]};">'
        f'<span style="background-color: {badge_bg}; color: {badge_fg}; '
        f'padding: 2px 6px; font-weight: bold;">[{esc_source} : {esc_status}]</span> '
        f"<b>{new_label}</b>"
        f'<br><span style="background-color: {pal["surface_bg"]}; '
        f'color: {pal["surface_muted_fg"]};">기준선: {old_label}</span>'
        f"</td>"
        f'<td align="right" valign="top" '
        f'style="background-color: {pal["surface_bg"]}; color: {pal["surface_fg"]};">'
        f'<span style="background-color: {pal["badge_add_bg"]}; color: {pal["badge_add_fg"]}; '
        f'padding: 2px 6px; font-weight: bold;">+{added}</span> '
        f'<span style="background-color: {pal["badge_del_bg"]}; color: {pal["badge_del_fg"]}; '
        f'padding: 2px 6px; font-weight: bold;">-{removed}</span>'
        f"</td>"
        f"</tr></table>"
    )

    diff_table = (
        f'<table width="100%" cellspacing="0" cellpadding="0" '
        f'style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
        + "".join(rows_html)
        + "</table>"
    )

    return (
        f'<div id="pyquaddir-inline-diff" style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'font-family: {FONT_STACK}; padding: 4px;">'
        f"{header_table}"
        f'<table width="100%" cellspacing="0" cellpadding="2" '
        f'style="background-color: {pal["page_bg"]};"><tr><td></td></tr></table>'
        f"{diff_table}"
        f"</div>"
    )


# ============================================================================
# 5. Directory X-Ray Analyzer & Qt 6 QTextBrowser HTML Renderer
# ============================================================================


def _extract_doc_excerpt(dir_path: Path, max_lines: int = 25) -> dict | None:
    """Extract XSS-safe preview lines from README.md / STATUS.md / README.txt."""
    chosen: Path | None = None
    for cand_name in README_CANDIDATES:
        cand_path = dir_path / cand_name
        if not is_reparse_or_symlink(cand_path) and cand_path.is_file():
            chosen = cand_path
            break

    if chosen is None:
        try:
            lower_lookup = {cand.lower(): idx for idx, cand in enumerate(README_CANDIDATES)}
            matched: list[tuple[int, Path]] = []
            with os.scandir(dir_path) as it:
                for entry in it:
                    if is_reparse_or_symlink(entry):
                        continue
                    idx = lower_lookup.get(entry.name.lower())
                    if idx is not None and entry.is_file(follow_symlinks=False):
                        matched.append((idx, Path(entry.path)))
            if matched:
                matched.sort(key=lambda pair: pair[0])
                chosen = matched[0][1]
        except OSError:
            return None

    if chosen is None:
        return None

    try:
        with open(chosen, "rb") as fh:
            raw = fh.read(65536)
    except OSError:
        return None

    text = _decode_text_bytes(raw)
    if text is None:
        return None

    all_lines = text.splitlines()
    excerpt_lines = all_lines[:max_lines]
    escaped_lines = [html.escape(line, quote=True) for line in excerpt_lines]
    return {
        "file_name": chosen.name,
        "lines": excerpt_lines,
        "escaped_lines": escaped_lines,
        "escaped_text": "\n".join(escaped_lines),
        "total_lines": len(all_lines),
        "truncated": len(all_lines) > max_lines,
    }


def build_directory_xray(
    dir_path,
    radar: dict | None = None,
    max_scan_entries: int = 1500,
    max_tree_children: int = 25,
) -> dict:
    """Build structured 2-level Directory X-Ray summary with change badges and excerpts."""
    abs_dir = Path(os.path.abspath(os.fspath(dir_path)))
    if is_reparse_or_symlink(abs_dir) or not abs_dir.is_dir():
        raise ValueError(f"Invalid or symlink/reparse directory: {dir_path}")

    direct_file_badges = dict((radar or {}).get("direct_file_badges", {}))
    direct_folder_badges = dict((radar or {}).get("direct_folder_badges", {}))
    changed_rel_list = list((radar or {}).get("changed_rel_paths", []))
    changed_rel_map = {
        item["rel_path"]: item["status"]
        for item in changed_rel_list
        if "rel_path" in item and "status" in item
    }

    direct_dirs: list[tuple[str, Path]] = []
    direct_files: list[tuple[str, Path, os.stat_result]] = []
    direct_file_bytes = 0
    scanned_count = 0
    scan_truncated = False

    ext_stats: dict[str, list[int]] = {}  # ext -> [count, bytes]
    recent_candidates: list[tuple[int, str, int]] = []  # (mtime_ns, rel_posix, size)

    def _record_file(rel_posix: str, name: str, st: os.stat_result) -> None:
        ext = Path(name).suffix.lower() or "(확장자 없음)"
        bucket = ext_stats.setdefault(ext, [0, 0])
        bucket[0] += 1
        bucket[1] += st.st_size
        recent_candidates.append((st.st_mtime_ns, rel_posix, st.st_size))

    try:
        with os.scandir(abs_dir) as it:
            lvl1_entries = list(it)
    except OSError:
        lvl1_entries = []

    lvl1_entries.sort(key=lambda e: (e.name.casefold(), e.name))

    for entry in lvl1_entries:
        if scanned_count >= max_scan_entries:
            scan_truncated = True
            break
        if is_reparse_or_symlink(entry):
            continue
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue

        scanned_count += 1
        if stat.S_ISDIR(st.st_mode):
            direct_dirs.append((entry.name, Path(entry.path)))
        elif stat.S_ISREG(st.st_mode):
            direct_files.append((entry.name, Path(entry.path), st))
            direct_file_bytes += st.st_size
            _record_file(entry.name, entry.name, st)

    # Level-2 scan + mini tree construction (folders first)
    lvl2_children_by_dir: dict[str, list[dict]] = {}
    for d_name, d_path in direct_dirs:
        if d_name in SNAPSHOT_IGNORED_DIRS:
            lvl2_children_by_dir[d_name] = []
            continue
        sub_dirs: list[dict] = []
        sub_files: list[dict] = []
        try:
            with os.scandir(d_path) as sub_it:
                sub_entries = list(sub_it)
        except OSError:
            sub_entries = []

        sub_entries.sort(key=lambda e: (e.name.casefold(), e.name))
        for sub_e in sub_entries:
            if scanned_count >= max_scan_entries:
                scan_truncated = True
                break
            if is_reparse_or_symlink(sub_e):
                continue
            try:
                sub_st = sub_e.stat(follow_symlinks=False)
            except OSError:
                continue

            scanned_count += 1
            rel_2 = f"{d_name}/{sub_e.name}"
            if stat.S_ISDIR(sub_st.st_mode):
                prefix_2 = rel_2 + "/"
                nested_changes = sum(
                    1 for rel_k in changed_rel_map if rel_k.startswith(prefix_2)
                )
                sub_dirs.append(
                    {
                        "name": sub_e.name,
                        "rel_path": rel_2,
                        "is_dir": True,
                        "size": 0,
                        "badge": f"Δ {nested_changes}" if nested_changes > 0 else None,
                    }
                )
            elif stat.S_ISREG(sub_st.st_mode):
                _record_file(rel_2, sub_e.name, sub_st)
                sub_files.append(
                    {
                        "name": sub_e.name,
                        "rel_path": rel_2,
                        "is_dir": False,
                        "size": sub_st.st_size,
                        "badge": changed_rel_map.get(rel_2),
                    }
                )

        combined_sub = sub_dirs + sub_files
        lvl2_children_by_dir[d_name] = combined_sub[: min(8, max(1, max_tree_children))]

    # Assemble Level-1 sorted items (folders first, then files)
    all_tree_lvl1: list[dict] = []
    for d_name, _ in direct_dirs:
        all_tree_lvl1.append(
            {
                "name": d_name,
                "rel_path": d_name,
                "is_dir": True,
                "size": 0,
                "badge": direct_folder_badges.get(d_name),
                "children": lvl2_children_by_dir.get(d_name, []),
            }
        )
    for f_name, _, f_st in direct_files:
        all_tree_lvl1.append(
            {
                "name": f_name,
                "rel_path": f_name,
                "is_dir": False,
                "size": f_st.st_size,
                "badge": direct_file_badges.get(f_name),
                "children": [],
            }
        )

    tree_cap = max(1, int(max_tree_children))
    mini_tree = all_tree_lvl1[:tree_cap]
    tree_truncated_count = max(0, len(all_tree_lvl1) - tree_cap)

    total_scanned_files = sum(v[0] for v in ext_stats.values())
    total_scanned_bytes = sum(v[1] for v in ext_stats.values())
    sorted_exts = sorted(
        ext_stats.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0])
    )[:6]
    top_extensions = []
    for ext_name, (cnt, b_sum) in sorted_exts:
        pct = (cnt * 100.0 / total_scanned_files) if total_scanned_files > 0 else 0.0
        byte_pct = (
            (b_sum * 100.0 / total_scanned_bytes) if total_scanned_bytes > 0 else 0.0
        )
        top_extensions.append(
            {
                "ext": ext_name,
                "count": cnt,
                "bytes": b_sum,
                "size_human": _format_bytes(b_sum),
                "percent": round(pct, 1),
                "bytes_percent": round(byte_pct, 1),
            }
        )

    recent_candidates.sort(key=lambda item: (-item[0], item[1]))
    recent_files = []
    for mtime_ns, rel_posix, size in recent_candidates[:5]:
        dt_str = datetime.datetime.fromtimestamp(mtime_ns / 1_000_000_000).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        recent_files.append(
            {
                "rel_path": rel_posix,
                "mtime_ns": mtime_ns,
                "mtime_str": dt_str,
                "size": size,
                "size_human": _format_bytes(size),
            }
        )

    if radar is not None:
        status_counts: dict[str, int] = {}
        for ch_item in changed_rel_list:
            code = ch_item.get("status", "M")
            status_counts[code] = status_counts.get(code, 0) + 1
        radar_banner = {
            "active": True,
            "engine": radar.get("engine"),
            "total_changed": int(radar.get("total_changed", 0)),
            "direct_changed_files": len(direct_file_badges),
            "direct_changed_folders": len(direct_folder_badges),
            "status_counts": status_counts,
            "snapshot_created_at": radar.get("snapshot_created_at"),
        }
    else:
        radar_banner = {
            "active": False,
            "engine": None,
            "total_changed": 0,
            "direct_changed_files": 0,
            "direct_changed_folders": 0,
            "status_counts": {},
            "snapshot_created_at": None,
        }

    doc_excerpt = _extract_doc_excerpt(abs_dir, max_lines=25)

    return {
        "dir_path": str(abs_dir),
        "dir_name": abs_dir.name or str(abs_dir),
        "summary": {
            "direct_dir_count": len(direct_dirs),
            "direct_file_count": len(direct_files),
            "direct_file_bytes": direct_file_bytes,
            "direct_file_size_human": _format_bytes(direct_file_bytes),
            "scanned_entries_count": scanned_count,
            "scan_truncated": scan_truncated,
        },
        "radar_banner": radar_banner,
        "mini_tree": mini_tree,
        "tree_truncated_count": tree_truncated_count,
        "top_extensions": top_extensions,
        "recent_files": recent_files,
        "doc_excerpt": doc_excerpt,
    }


def render_directory_xray_html(xray: dict, dark_mode: bool = False) -> str:
    """Render structured Directory X-Ray dictionary into Qt 6 QTextBrowser table HTML."""
    pal = DIFF_XRAY_PALETTES["dark" if dark_mode else "light"]
    dir_name = html.escape(str(xray.get("dir_name", "")), quote=True)
    dir_path = html.escape(str(xray.get("dir_path", "")), quote=True)
    summary = xray.get("summary", {})
    d_dirs = int(summary.get("direct_dir_count", 0))
    d_files = int(summary.get("direct_file_count", 0))
    d_size = html.escape(str(summary.get("direct_file_size_human", "0 B")), quote=True)
    scanned_n = int(summary.get("scanned_entries_count", 0))

    sections: list[str] = []

    # 1. Summary KPI Header Table
    sections.append(
        f'<table width="100%" cellspacing="0" cellpadding="6" '
        f'style="background-color: {pal["surface_bg"]}; color: {pal["surface_fg"]}; '
        f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
        f"<tr>"
        f'<td colspan="4" style="background-color: {pal["surface_bg"]}; '
        f'color: {pal["surface_fg"]}; font-size: 14px; font-weight: bold;">'
        f"[X-RAY] {dir_name}"
        f'<br><span style="background-color: {pal["surface_bg"]}; '
        f'color: {pal["surface_muted_fg"]}; font-size: 11px; font-weight: normal;">'
        f"{dir_path}</span></td></tr>"
        f"<tr>"
        f'<td width="25%" style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'border: 1px solid {pal["border"]};">직속 폴더: <b>{d_dirs}</b></td>'
        f'<td width="25%" style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'border: 1px solid {pal["border"]};">직속 파일: <b>{d_files}</b></td>'
        f'<td width="25%" style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'border: 1px solid {pal["border"]};">직속 용량: <b>{d_size}</b></td>'
        f'<td width="25%" style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'border: 1px solid {pal["border"]};">2단계 스캔: <b>{scanned_n}</b></td>'
        f"</tr></table>"
    )

    # 2. Change Radar Banner
    banner = xray.get("radar_banner") or {}
    if banner.get("active"):
        eng = html.escape(str(banner.get("engine") or "").upper(), quote=True)
        tot_chg = int(banner.get("total_changed", 0))
        st_counts = banner.get("status_counts") or {}
        breakdown = ", ".join(
            f"{html.escape(str(k), quote=True)}:{int(v)}"
            for k, v in sorted(st_counts.items())
        )
        if not breakdown:
            breakdown = "변경 없음"
        snap_ts = banner.get("snapshot_created_at")
        snap_note = (
            f" | 기준선: {html.escape(str(snap_ts), quote=True)}" if snap_ts else ""
        )
        sections.append(
            f'<table width="100%" cellspacing="0" cellpadding="6" '
            f'style="background-color: {pal["banner_bg"]}; color: {pal["banner_fg"]}; '
            f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
            f"<tr>"
            f'<td style="background-color: {pal["banner_bg"]}; color: {pal["banner_fg"]};">'
            f"<b>[{eng} 변경 레이더]</b> 총 <b>{tot_chg}</b>개 변경 ({breakdown}){snap_note}"
            f"</td></tr></table>"
        )

    # 3. 2-Level Mini Directory Tree
    tree_rows: list[str] = []
    for node in xray.get("mini_tree", []):
        n_name = html.escape(str(node.get("name", "")), quote=True)
        is_dir = bool(node.get("is_dir"))
        prefix_lbl = "[DIR]" if is_dir else "[FILE]"
        badge = node.get("badge")
        badge_span = ""
        if badge:
            b_bg, b_fg = _badge_colors_for_status(str(badge), pal)
            esc_b = html.escape(str(badge), quote=True)
            badge_span = (
                f' <span style="background-color: {b_bg}; color: {b_fg}; '
                f'padding: 1px 5px; font-weight: bold;">{esc_b}</span>'
            )
        size_lbl = (
            ""
            if is_dir
            else html.escape(_format_bytes(int(node.get("size", 0))), quote=True)
        )
        tree_rows.append(
            f"<tr>"
            f'<td style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'padding: 2px 6px;"><b>{prefix_lbl}</b> {n_name}{badge_span}</td>'
            f'<td width="90" align="right" style="background-color: {pal["page_bg"]}; '
            f'color: {pal["muted_fg"]}; padding: 2px 6px;">{size_lbl}</td>'
            f"</tr>"
        )
        for child in node.get("children", []):
            c_name = html.escape(str(child.get("name", "")), quote=True)
            c_dir = bool(child.get("is_dir"))
            c_pref = "[DIR]" if c_dir else "[FILE]"
            c_badge = child.get("badge")
            c_badge_span = ""
            if c_badge:
                cb_bg, cb_fg = _badge_colors_for_status(str(c_badge), pal)
                esc_cb = html.escape(str(c_badge), quote=True)
                c_badge_span = (
                    f' <span style="background-color: {cb_bg}; color: {cb_fg}; '
                    f'padding: 1px 5px; font-weight: bold;">{esc_cb}</span>'
                )
            c_size = (
                ""
                if c_dir
                else html.escape(_format_bytes(int(child.get("size", 0))), quote=True)
            )
            tree_rows.append(
                f"<tr>"
                f'<td style="background-color: {pal["page_bg"]}; color: {pal["muted_fg"]}; '
                f'padding: 2px 6px 2px 24px;">└ {c_pref} {c_name}{c_badge_span}</td>'
                f'<td width="90" align="right" style="background-color: {pal["page_bg"]}; '
                f'color: {pal["muted_fg"]}; padding: 2px 6px;">{c_size}</td>'
                f"</tr>"
            )

    trunc_n = int(xray.get("tree_truncated_count", 0))
    if trunc_n > 0:
        tree_rows.append(
            f"<tr><td colspan=\"2\" style=\"background-color: {pal['surface_bg']}; "
            f"color: {pal['surface_fg']}; padding: 3px 6px;\">"
            f"... 외 {trunc_n}개 직속 항목 생략됨</td></tr>"
        )
    if not tree_rows:
        tree_rows.append(
            f"<tr><td colspan=\"2\" style=\"background-color: {pal['page_bg']}; "
            f"color: {pal['muted_fg']}; padding: 4px 6px;\">(비어 있는 폴더)</td></tr>"
        )

    sections.append(
        f'<table width="100%" cellspacing="0" cellpadding="3" '
        f'style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
        f'<tr><td colspan="2" style="background-color: {pal["surface_bg"]}; '
        f'color: {pal["surface_fg"]}; font-weight: bold; padding: 4px 6px;">'
        f"2단계 미니 디렉터리 트리</td></tr>"
        + "".join(tree_rows)
        + "</table>"
    )

    # 4. Top 6 Extensions Proportion Bar Table
    ext_rows: list[str] = []
    for ext_item in xray.get("top_extensions", []):
        ext_lbl = html.escape(str(ext_item.get("ext", "")), quote=True)
        cnt = int(ext_item.get("count", 0))
        pct = float(ext_item.get("percent", 0.0))
        fill_w = max(2, min(100, int(round(pct)))) if cnt > 0 else 0
        rem_w = 100 - fill_w
        bar_cells = ""
        if fill_w > 0:
            bar_cells += (
                f'<td width="{fill_w}%" '
                f'style="background-color: {pal["bar_fill_bg"]}; height: 10px;"></td>'
            )
        if rem_w > 0:
            bar_cells += (
                f'<td width="{rem_w}%" '
                f'style="background-color: {pal["bar_track_bg"]}; height: 10px;"></td>'
            )
        bar_html = (
            f'<table width="100%" cellspacing="0" cellpadding="0"><tr>{bar_cells}</tr></table>'
        )
        ext_rows.append(
            f"<tr>"
            f'<td width="110" style="background-color: {pal["page_bg"]}; '
            f'color: {pal["body_fg"]}; padding: 2px 6px;"><b>{ext_lbl}</b></td>'
            f'<td style="background-color: {pal["page_bg"]}; padding: 2px 6px;">{bar_html}</td>'
            f'<td width="120" align="right" style="background-color: {pal["page_bg"]}; '
            f'color: {pal["muted_fg"]}; padding: 2px 6px;">{cnt}개 ({pct:.1f}%)</td>'
            f"</tr>"
        )
    if ext_rows:
        sections.append(
            f'<table width="100%" cellspacing="0" cellpadding="3" '
            f'style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
            f'<tr><td colspan="3" style="background-color: {pal["surface_bg"]}; '
            f'color: {pal["surface_fg"]}; font-weight: bold; padding: 4px 6px;">'
            f"상위 확장자 비중 (Top 6)</td></tr>"
            + "".join(ext_rows)
            + "</table>"
        )

    # 5. Top 5 Recently Modified Files Table
    rec_rows: list[str] = []
    for rec in xray.get("recent_files", []):
        r_path = html.escape(str(rec.get("rel_path", "")), quote=True)
        r_time = html.escape(str(rec.get("mtime_str", "")), quote=True)
        r_size = html.escape(str(rec.get("size_human", "")), quote=True)
        rec_rows.append(
            f"<tr>"
            f'<td style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'padding: 2px 6px;">{r_path}</td>'
            f'<td width="145" align="right" style="background-color: {pal["page_bg"]}; '
            f'color: {pal["muted_fg"]}; padding: 2px 6px;">{r_time}</td>'
            f'<td width="85" align="right" style="background-color: {pal["page_bg"]}; '
            f'color: {pal["muted_fg"]}; padding: 2px 6px;">{r_size}</td>'
            f"</tr>"
        )
    if rec_rows:
        sections.append(
            f'<table width="100%" cellspacing="0" cellpadding="3" '
            f'style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
            f'<tr><td colspan="3" style="background-color: {pal["surface_bg"]}; '
            f'color: {pal["surface_fg"]}; font-weight: bold; padding: 4px 6px;">'
            f"최근 수정 파일 (Top 5)</td></tr>"
            + "".join(rec_rows)
            + "</table>"
        )

    # 6. README / STATUS Excerpt Table (up to 25 lines, XSS escaped)
    doc_ex = xray.get("doc_excerpt")
    if doc_ex and isinstance(doc_ex, dict):
        doc_title = html.escape(str(doc_ex.get("file_name", "README")), quote=True)
        raw_lines = doc_ex.get("lines", [])
        safe_body = "<br>".join(
            html.escape(str(line), quote=True) for line in raw_lines[:25]
        )
        trunc_suffix = (
            f'<br><span style="background-color: {pal["page_bg"]}; '
            f'color: {pal["muted_fg"]};">... (25줄 이후 생략됨)</span>'
            if doc_ex.get("truncated")
            else ""
        )
        sections.append(
            f'<table width="100%" cellspacing="0" cellpadding="6" '
            f'style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'border: 1px solid {pal["border"]}; font-family: {FONT_STACK}; font-size: 12px;">'
            f'<tr><td style="background-color: {pal["surface_bg"]}; '
            f'color: {pal["surface_fg"]}; font-weight: bold;">'
            f"문서 요약 발췌 — {doc_title}</td></tr>"
            f'<tr><td style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
            f'white-space: pre-wrap;">{safe_body}{trunc_suffix}</td></tr></table>'
        )

    spacer = (
        f'<table width="100%" cellspacing="0" cellpadding="2" '
        f'style="background-color: {pal["page_bg"]};"><tr><td></td></tr></table>'
    )
    return (
        f'<div id="pyquaddir-dir-xray" style="background-color: {pal["page_bg"]}; color: {pal["body_fg"]}; '
        f'font-family: {FONT_STACK}; padding: 4px;">'
        + spacer.join(sections)
        + "</div>"
    )


# ============================================================================
# 6. Background Asynchronous Scan Coordinator (`AsyncScanCoordinator`)
# ============================================================================


class AsyncScanCoordinator:
    """Generation-token async scan coordinator backed by ThreadPoolExecutor."""

    def __init__(self, max_workers: int = 2) -> None:
        self._lock = threading.Lock()
        self._generations: dict[str, int] = {}
        self._in_flight: set[concurrent.futures.Future] = set()
        self._closed = False
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(1, int(max_workers)),
            thread_name_prefix="pyquaddir_scan",
        )

    def _on_future_done(self, fut: concurrent.futures.Future) -> None:
        with self._lock:
            self._in_flight.discard(fut)

    def submit_latest(
        self, slot_key: str, fn, *args, **kwargs
    ) -> tuple[int, concurrent.futures.Future]:
        """Advance `slot_key` generation token immediately and submit background task."""
        key = str(slot_key)
        with self._lock:
            if self._closed:
                raise RuntimeError("AsyncScanCoordinator is already shut down.")
            token = self._generations.get(key, 0) + 1
            self._generations[key] = token
            fut = self._executor.submit(fn, *args, **kwargs)
            self._in_flight.add(fut)
        fut.add_done_callback(self._on_future_done)
        return (token, fut)

    def is_current(self, slot_key: str, token: int) -> bool:
        """Return True only when `token` matches the latest generation for `slot_key`."""
        key = str(slot_key)
        with self._lock:
            return not self._closed and self._generations.get(key) == token

    def wait_for_all(self, timeout: float = 5.0) -> bool:
        """Wait for all active tasks to finish within `timeout` seconds."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            with self._lock:
                pending = list(self._in_flight)
            if not pending:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            _, not_done = concurrent.futures.wait(pending, timeout=remaining)
            if not_done:
                return False

    def shutdown(self, wait: bool = True) -> None:
        """Invalidate active slots and shut down worker pool cleanly."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._generations.clear()
        self._executor.shutdown(wait=wait, cancel_futures=not wait)

    def __enter__(self) -> "AsyncScanCoordinator":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.shutdown(wait=True)
