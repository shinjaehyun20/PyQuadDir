"""Deterministic pre-release version-parity and contract verification gate."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_TESTS = (
    "tests/test_phase1_integration.py",
    "tests/test_shutdown_regression.py",
    "tests/test_version_ui.py",
    "tests/test_column_resize.py",
    "tests/test_eight_panes.py",
    "tests/test_workspace_ui.py",
)


def check_version_parity() -> str:
    sys.path.insert(0, str(ROOT))
    import build_exe
    import pyquaddir_version

    expected = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    expected_tuple = (*map(int, expected.split(".")), 0)

    failures: list[str] = []
    if pyquaddir_version.APP_VERSION != expected:
        failures.append(f"pyquaddir_version.APP_VERSION={pyquaddir_version.APP_VERSION!r} != {expected!r}")
    if build_exe.APP_VERSION != expected_tuple:
        failures.append(f"build_exe.APP_VERSION={build_exe.APP_VERSION!r} != {expected_tuple!r}")

    text_checks = (
        ("README.md", f"Source-v{expected}"),
        ("README.md", f"releases/download/v{expected}/PyQuadDir.exe"),
        ("STATUS.md", f"Source Version**: `v{expected}`"),
        ("version_info.txt", f"FileVersion', '{expected}.0'"),
        ("version_info.txt", f"filevers=({', '.join(map(str, expected_tuple))})"),
        ("tests/test_version_ui.py", f"현재 버전: {expected}"),
        ("tests/test_shutdown_regression.py", f"({', '.join(map(str, expected_tuple))})"),
    )
    for rel, needle in text_checks:
        content = (ROOT / rel).read_text(encoding="utf-8")
        if needle not in content:
            failures.append(f"{rel} missing {needle!r}")

    if failures:
        raise RuntimeError("VERSION_PARITY_FAIL:\n- " + "\n- ".join(failures))
    return expected


def run_contract_tests() -> None:
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, "-B", "-m", "pytest", *CONTRACT_TESTS, "-ra"]
    proc = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)


def main() -> int:
    expected = check_version_parity()
    print(f"VERSION_PARITY_OK: v{expected}")
    run_contract_tests()
    print(f"RELEASE_GATE_PASS: v{expected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
