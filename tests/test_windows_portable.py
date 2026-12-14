"""Start a freshly unpacked build in a clean Windows runner or test the local release ZIP."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlretrieve
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from pyquaddir_version import APP_VERSION

ROOT = Path(__file__).resolve().parents[1]


def build_runner_copy(work):
    # Only hosted Windows CI builds a disposable binary. Never change the local
    # interpreter, distribution directory or installed desktop shortcuts.
    src = work / "src"
    src.mkdir()
    for path in [*ROOT.glob("*.py"), ROOT/"pyproject.toml"]:
        shutil.copyfile(path, src/path.name)
    env = work / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", env], check=True)
    python = env / "Scripts" / "python.exe"
    subprocess.run([python, "-m", "pip", "install", "pyinstaller==6.16.0",
                    "pyinstaller-hooks-contrib==2025.9"], check=True, timeout=150)
    subprocess.run([python, "build_exe.py", "--system-msvc-runtime", "--onedir", "--no-open"],
                   check=True, cwd=src, timeout=240)
    test_zip = work / "runner.zip"
    # Reproduce the distribution layout, including all third-party notices.
    reference = work / "reference.zip"
    urlretrieve("https://github.com/shinjaehyun20/PyQuadDir/releases/download/"
                "v3.3.0/PyQuadDir-v3.3.0-Windows-x64.zip", reference)
    assert sha256(reference.read_bytes()).hexdigest() == (
        "055d30935496363ce7f3e5139b94efadb1b009f0ccc1b9be976fc38793f8703b")
    with ZipFile(test_zip, "w", ZIP_DEFLATED) as out, ZipFile(reference) as old:
        dist = src/"dist"/"PyQuadDir"
        for file in sorted(dist.rglob("*")):
            if file.is_file():
                out.write(file, file.relative_to(dist).as_posix())
        for name in old.namelist():
            if name.startswith("licenses/"):
                out.writestr(name, old.read(name))
    return test_zip


@pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop required")
def test_unpacked_window(tmp_path, capsys):
    if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted":
        bundle = build_runner_copy(tmp_path)
    else:
        bundle = ROOT/"dist"/f"PyQuadDir-v{APP_VERSION}-Windows-x64.zip"
        if not bundle.is_file() or not (bundle.parent/"SHA256SUMS.txt").is_file():
            pytest.skip("Build the local Windows release ZIP before checking the packaged window")
        hashes = {name: value for value, name in
                  (line.split() for line in (bundle.parent/"SHA256SUMS.txt").read_text().splitlines())}
        assert sha256(bundle.read_bytes()).hexdigest() == hashes[bundle.name]
    with ZipFile(bundle) as archive:
        assert "_internal/pyproject.toml" in archive.namelist()
        assert any(name.startswith("licenses/") for name in archive.namelist())
        archive.extractall("\\\\?\\" + str(tmp_path/"unpacked"))
        exe = tmp_path/"unpacked"/"PyQuadDir.exe"
    run = subprocess.run([sys.executable, ROOT/"tools"/"windows_smoke.py", exe],
                         check=True, capture_output=True, text=True, timeout=55)
    qt, tk = [json.loads(line) for line in run.stdout.splitlines() if line.startswith("{")]
    with capsys.disabled():
        print(f"Windows ZIP | Qt {qt['window_ms']} ms | Tk {tk['window_ms']} ms | {qt['loaded_ms']}", flush=True)
    assert qt["engine"] == "default" and qt["panes"] == tk["panes"] == 4
    if qt["window_ms"] > 3000 and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted":
        # Only after timing the packaged first launch, diagnose expensive UI
        # calls on the hosted VM. Never open a diagnostic window locally.
        with capsys.disabled():
            subprocess.run([sys.executable, "-c", """
import cProfile, pstats, sys, tempfile
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFontDatabase
import pyquaddir as app
app.set_active_profile(profile_dir=tempfile.mkdtemp())
pr = cProfile.Profile()
def report(qt):
    pr.disable()
    print('Korean font families:', QFontDatabase.families(QFontDatabase.WritingSystem.Korean))
    pstats.Stats(pr).strip_dirs().sort_stats('tottime').print_stats(20)
    pstats.Stats(pr).strip_dirs().sort_stats('cumtime').print_stats(20)
    return 0
QApplication.exec = report
pr.enable()
app.run_pyqt6_app()
"""], cwd=ROOT, env=dict(os.environ, QT_QPA_PLATFORM="windows"), timeout=35)
    assert qt["window_ms"] <= 3000, qt
