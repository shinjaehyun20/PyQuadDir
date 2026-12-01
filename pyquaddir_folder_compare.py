"""Read-only, left-to-right line comparison for a selected panel comparison row."""
from __future__ import annotations

import codecs
import html
import os
from pathlib import Path
import stat
from typing import TYPE_CHECKING

from pyquaddir_xray_diff import (
    MAX_DIFF_FILE_BYTES,
    _build_structured_diff,
    _decode_text_bytes,
    is_reparse_or_symlink,
    render_unified_diff_html,
)

if TYPE_CHECKING:
    from pyquaddir_addons import CompareEntry, CompareSummary


def _read_side(root: Path, path: Path, expected: bool) -> bytes | None:
    # Recheck the displayed row: paths may have moved or changed since comparison.
    relative = path.relative_to(root)
    if not relative.parts or ".." in relative.parts:
        raise ValueError("선택한 패널의 파일 경로를 확인할 수 없습니다.")
    if any(is_reparse_or_symlink(parent) for parent in (path, *path.parents)):
        raise ValueError("링크 또는 재분석 지점을 통과하는 경로입니다.")
    if not expected:
        if os.path.lexists(path):
            raise ValueError("비교 후 파일이 추가됐습니다. 목록에서 다시 비교해 주세요.")
        return None
    before = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("일반 파일만 줄 단위로 비교할 수 있습니다.")
    if before.st_size > MAX_DIFF_FILE_BYTES:
        raise ValueError(f"파일당 {MAX_DIFF_FILE_BYTES:,}바이트까지 줄 단위로 표시합니다.")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(before, opened):
            raise ValueError("비교 중 파일이 교체됐습니다. 다시 비교해 주세요.")
        data = stream.read(MAX_DIFF_FILE_BYTES + 1)
        after = os.fstat(stream.fileno())
        if after.st_size != opened.st_size or after.st_mtime_ns != opened.st_mtime_ns or len(data) != after.st_size:
            raise ValueError("비교 중 파일이 변경됐습니다. 다시 비교해 주세요.")
    return data


def _text(data: bytes) -> str | None:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            result = data.decode("utf-16")
        except UnicodeDecodeError:
            return None
    else:
        result = _decode_text_bytes(data.removeprefix(codecs.BOM_UTF8))
    if result is None or any(ord(ch) < 32 and ch not in "\r\n\t\f" for ch in result):
        return None
    return result


def open_pair_diff(parent, summary: CompareSummary, entry: CompareEntry, *, dark_mode: bool, qt_mods=None):
    """Show the selected entry with the left pane as the baseline and the right as the result."""
    from pyquaddir_addons import CompareStatus, _load_qt6, _open_file_diff_detail_dialog

    relative = entry.rel_display
    left_root, right_root = Path(summary.left_root), Path(summary.right_root)
    left_path = Path(entry.left_path) if entry.left_path else left_root / relative
    right_path = Path(entry.right_path) if entry.right_path else right_root / relative
    old_label = f"좌측 · {left_path}" if entry.left_path else f"좌측 · {left_path} (파일 없음)"
    new_label = f"우측 · {right_path}" if entry.right_path else f"우측 · {right_path} (파일 없음)"
    bundle = dict(source="폴더 비교", old_label=old_label, new_label=new_label, status="M")
    note = ""
    try:
        if entry.status == CompareStatus.SKIPPED_LINK:
            raise ValueError("링크 항목은 열지 않습니다.")
        if entry.is_dir:
            raise ValueError("폴더 항목입니다. 파일을 선택하면 줄별 변경 내용을 볼 수 있습니다.")
        left = _read_side(left_root, left_path, entry.left_path is not None)
        right = _read_side(right_root, right_path, entry.right_path is not None)
        bundle["status"] = "A" if left is None else "D" if right is None else "M"
        before, after = _text(left or b""), _text(right or b"")
        if before is None or after is None:
            left_size = "없음" if left is None else f"{len(left):,}바이트"
            right_size = "없음" if right is None else f"{len(right):,}바이트"
            comparison = "내용 동일" if left == right else "내용 다름"
            note = f"바이너리 또는 지원하지 않는 인코딩입니다. {comparison} · 좌측 {left_size} / 우측 {right_size}"
        elif left == right:
            note = "양쪽 모두 빈 파일입니다." if not left else "양쪽 파일 내용이 같습니다."
        else:
            old_lines, new_lines = before.splitlines(), after.splitlines()
            if len(old_lines) > 5000 or len(new_lines) > 5000:
                raise ValueError("한 파일이 5,000줄을 초과해 줄 단위 미리보기를 생략합니다.")
            if old_lines == new_lines:
                if left is None:
                    note = "우측에 빈 파일이 추가됐습니다."
                elif right is None:
                    note = "우측에서 빈 파일이 삭제됐습니다."
                else:
                    note = "줄 내용은 같지만 줄바꿈 또는 인코딩이 다릅니다."
            else:
                added, removed, hunks, lines, patch = _build_structured_diff(
                    old_lines, new_lines, old_label, new_label, 3
                )
                bundle.update(added_lines=added, removed_lines=removed, hunks=hunks, lines=lines,
                              unified_diff_text=patch)
    except (OSError, ValueError) as exc:
        note = f"미리보기 안내 · {exc}"
    if note:
        diff_html = "<p>" + html.escape(note) + "</p>"
    else:
        diff_html = render_unified_diff_html(bundle, dark_mode=dark_mode)
    qt = _load_qt6(qt_mods)
    dialog = _open_file_diff_detail_dialog(
        parent, relative, bundle, diff_html, dark_mode=dark_mode, qt_mods=qt
    )
    dialog.setWindowTitle(f"파일 비교 · 좌측 → 우측 · {relative}")
    header = dialog.layout().itemAt(0).widget()
    header.setTextFormat(qt["QtCore"].Qt.TextFormat.PlainText)
    header.setText(f"{old_label}\n{new_label}")
    dialog.btn_copy_diff.setEnabled(bool(bundle.get("unified_diff_text")))
    return dialog
