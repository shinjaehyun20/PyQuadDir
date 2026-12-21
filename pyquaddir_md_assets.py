# File: pyquaddir_md_assets.py
"""오프라인 마크다운·Mermaid 뷰어용 로컬 에셋 탐색기, 다크/라이트 에디토리얼 CSS 및 CSP 정책."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from pathlib import Path

MERMAID_BUNDLE_FILENAME = "mermaid.min.js"

EDITORIAL_PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg_base": "#111318",
        "bg_surface": "#181B22",
        "bg_elevated": "#222631",
        "border_subtle": "#2A2F3D",
        "text_primary": "#ECEFF4",
        "text_secondary": "#A7B0C0",
        "text_muted": "#7A8499",
        "accent_primary": "#5E81F4",
        "accent_soft": "rgba(94, 129, 244, 0.16)",
        "code_bg": "#151820",
        "find_hit_bg": "#5A4314",
        "find_hit_fg": "#FFE08A",
    },
    "light": {
        "bg_base": "#F3F5F8",
        "bg_surface": "#FFFFFF",
        "bg_elevated": "#EDF0F5",
        "border_subtle": "#DFE3EC",
        "text_primary": "#161922",
        "text_secondary": "#4A5365",
        "text_muted": "#6B7487",
        "accent_primary": "#3B5BDB",
        "accent_soft": "rgba(59, 91, 219, 0.12)",
        "code_bg": "#F1F3F7",
        "find_hit_bg": "#FFE8A3",
        "find_hit_fg": "#4A2E00",
    },
}

_STRICT_OFFLINE_CSP = (
    "default-src 'none'; "
    "style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; "
    "img-src data:; "
    "connect-src 'none';"
)


def get_csp_header() -> str:
    """외부 네트워크 및 원격 리소스 연결을 완전 차단하는 오프라인 보안 CSP 문자열을 반환한다."""
    return _STRICT_OFFLINE_CSP


def resolve_local_mermaid_js(
    search_dirs: Iterable[Path | str] | None = None,
) -> Path | None:
    """로컬 디스크에 번들링된 mermaid.min.js 경로를 탐지한다. 없으면 None을 반환한다."""
    candidate_files: list[Path] = []

    if search_dirs is not None:
        for base in search_dirs:
            base_path = Path(base).expanduser()
            if base_path.is_file() and base_path.name == MERMAID_BUNDLE_FILENAME:
                candidate_files.append(base_path)
            else:
                candidate_files.extend(
                    (
                        base_path / MERMAID_BUNDLE_FILENAME,
                        base_path / "assets" / MERMAID_BUNDLE_FILENAME,
                        base_path / "md_assets" / MERMAID_BUNDLE_FILENAME,
                    )
                )

    env_override = os.environ.get("PYQUADDIR_MERMAID_JS", "").strip()
    if env_override:
        candidate_files.append(Path(env_override).expanduser())

    module_dir = Path(__file__).resolve().parent
    roots = [module_dir]
    meipass = getattr(sys, "_MEIPASS", None)
    if isinstance(meipass, str) and meipass:
        roots.append(Path(meipass))

    for root in roots:
        candidate_files.extend(
            (
                root / MERMAID_BUNDLE_FILENAME,
                root / "assets" / MERMAID_BUNDLE_FILENAME,
                root / "md_assets" / MERMAID_BUNDLE_FILENAME,
                root / "vendor" / MERMAID_BUNDLE_FILENAME,
            )
        )

    for candidate in candidate_files:
        if candidate.is_file():
            return candidate.resolve()
    return None


def build_editorial_css(theme: str = "dark") -> str:
    """다크/라이트 3단 표면 토큰과 한글 가독성 규격을 따르는 오프라인 마크다운·Mermaid CSS를 생성한다."""
    normalized = "light" if isinstance(theme, str) and theme.strip().lower() == "light" else "dark"
    p = EDITORIAL_PALETTES[normalized]

    return f"""
:root {{
    color-scheme: {normalized};
    --md-bg-base: {p["bg_base"]};
    --md-bg-surface: {p["bg_surface"]};
    --md-bg-elevated: {p["bg_elevated"]};
    --md-border: {p["border_subtle"]};
    --md-text-primary: {p["text_primary"]};
    --md-text-secondary: {p["text_secondary"]};
    --md-text-muted: {p["text_muted"]};
    --md-accent: {p["accent_primary"]};
    --md-accent-soft: {p["accent_soft"]};
    --md-code-bg: {p["code_bg"]};
    --md-font-sans: "Pretendard Variable", "Pretendard", "Malgun Gothic", "Segoe UI", sans-serif;
    --md-font-mono: "JetBrains Mono", "Consolas", "Malgun Gothic", monospace;
}}

*, *::before, *::after {{
    box-sizing: border-box;
}}

html, body {{
    margin: 0;
    padding: 0;
    background-color: var(--md-bg-base);
    color: var(--md-text-primary);
    font-family: var(--md-font-sans);
    font-size: 14.5px;
    line-height: 1.68;
    word-break: keep-all;
    overflow-wrap: break-word;
    font-variant-numeric: tabular-nums;
}}

.md-document {{
    max-width: 880px;
    margin: 0 auto;
    padding: 28px 32px 64px 32px;
}}

/* Block Hover & Inline Live Edit Focus */
.md-block {{
    position: relative;
    border-radius: 8px;
    padding: 4px 8px;
    margin: 2px -8px;
    border: 1px solid transparent;
}}

.md-block:hover {{
    background-color: var(--md-bg-surface);
}}

.md-block[data-editing="true"],
.md-block:focus-within {{
    background-color: var(--md-bg-surface);
    border-color: var(--md-accent);
    box-shadow: 0 0 0 2px var(--md-accent-soft);
    outline: none;
}}

.md-inline-editor {{
    width: 100%;
    background-color: var(--md-bg-surface);
    color: var(--md-text-primary);
    border: none;
    outline: none;
    resize: vertical;
    font-family: inherit;
    font-size: inherit;
    line-height: inherit;
}}

/* Headings */
h1, h2, h3, h4, h5, h6 {{
    color: var(--md-text-primary);
    font-weight: 600;
    line-height: 1.38;
    margin-top: 1.35em;
    margin-bottom: 0.45em;
}}

h1 {{
    font-size: 1.65rem;
    padding-bottom: 0.3em;
    border-bottom: 1px solid var(--md-border);
}}

h2 {{
    font-size: 1.32rem;
    padding-bottom: 0.22em;
    border-bottom: 1px solid var(--md-border);
}}

h3 {{
    font-size: 1.12rem;
}}

p {{
    margin: 0.45em 0;
}}

/* Lists & Checkboxes */
ul, ol {{
    margin: 0.45em 0;
    padding-left: 1.55em;
}}

li {{
    margin: 0.24em 0;
}}

input.md-task-checkbox {{
    accent-color: var(--md-accent);
    width: 15px;
    height: 15px;
    margin-right: 6px;
    vertical-align: -2px;
    cursor: pointer;
}}

/* Blockquote */
blockquote {{
    margin: 0.75em 0;
    padding: 8px 14px;
    background-color: var(--md-bg-surface);
    border-left: 3px solid var(--md-accent);
    border-radius: 0 8px 8px 0;
    color: var(--md-text-secondary);
}}

/* GFM Tables & Direct Cell Editing */
table.md-table {{
    width: 100%;
    border-collapse: collapse;
    margin: 0.85em 0;
    background-color: var(--md-bg-surface);
    border: 1px solid var(--md-border);
    border-radius: 8px;
    overflow: hidden;
    font-variant-numeric: tabular-nums;
}}

table.md-table th,
table.md-table td {{
    border: 1px solid var(--md-border);
    padding: 8px 12px;
    text-align: left;
    vertical-align: top;
}}

table.md-table th {{
    background-color: var(--md-bg-elevated);
    color: var(--md-text-primary);
    font-weight: 600;
}}

table.md-table td[contenteditable="true"]:focus,
table.md-table th[contenteditable="true"]:focus {{
    background-color: var(--md-bg-elevated);
    outline: 2px solid var(--md-accent);
    outline-offset: -2px;
}}

/* Code & Frontmatter */
code {{
    font-family: var(--md-font-mono);
    font-size: 0.88em;
    background-color: var(--md-bg-elevated);
    padding: 0.15em 0.42em;
    border-radius: 5px;
}}

pre {{
    margin: 0.85em 0;
    padding: 14px 16px;
    background-color: var(--md-code-bg);
    border: 1px solid var(--md-border);
    border-radius: 10px;
    overflow-x: auto;
}}

pre code {{
    background: transparent;
    padding: 0;
    font-size: 13px;
    line-height: 1.55;
}}

.md-frontmatter-card {{
    background-color: var(--md-bg-surface);
    border: 1px solid var(--md-border);
    border-radius: 10px;
    padding: 10px 14px;
    margin-bottom: 18px;
    font-family: var(--md-font-mono);
    font-size: 12.5px;
    color: var(--md-text-secondary);
}}

/* Mermaid Diagram Card & Click-to-Edit Drawer */
.md-mermaid-card {{
    background-color: var(--md-bg-surface);
    border: 1px solid var(--md-border);
    border-radius: 12px;
    padding: 16px;
    margin: 1em 0;
    cursor: pointer;
}}

.md-mermaid-card:hover {{
    border-color: var(--md-accent);
}}

.md-mermaid-stage {{
    display: flex;
    justify-content: center;
    align-items: center;
    overflow-x: auto;
    min-height: 48px;
}}

.md-mermaid-drawer {{
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--md-border);
}}

.md-mermaid-textarea {{
    width: 100%;
    min-height: 120px;
    padding: 10px 12px;
    background-color: var(--md-code-bg);
    color: var(--md-text-primary);
    border: 1px solid var(--md-border);
    border-radius: 8px;
    font-family: var(--md-font-mono);
    font-size: 13px;
    line-height: 1.5;
    outline: none;
}}

.md-mermaid-textarea:focus {{
    border-color: var(--md-accent);
}}

/* Find Highlight (Ctrl+F) */
mark.md-find-hit {{
    background-color: {p["find_hit_bg"]};
    color: {p["find_hit_fg"]};
    padding: 1px 2px;
    border-radius: 3px;
}}

/* Slim 6px Scrollbar */
::-webkit-scrollbar {{
    width: 6px;
    height: 6px;
}}

::-webkit-scrollbar-track {{
    background: transparent;
}}

::-webkit-scrollbar-thumb {{
    background-color: var(--md-border);
    border-radius: 3px;
}}

::-webkit-scrollbar-thumb:hover {{
    background-color: var(--md-text-muted);
}}
""".strip() + "\n"
