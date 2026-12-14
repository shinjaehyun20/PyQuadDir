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
    candidate = src / "pyquaddir.py"
    code = candidate.read_text(encoding="utf-8")
    code = code.replace("import argparse", "import time as _clock\n_marks = {}\ndef _mark(name):\n    _marks[name] = round(_clock.perf_counter()*1000)\n_mark('start')\nimport argparse", 1)
    for needle, event in [
        ("    app = QApplication(sys.argv)", "qt_init"),
        ("    app.setApplicationName(", "qt_ready"),
        ("    win = QDirMainWindow()", "window"),
        ("                self.jobs = Jobs(self)", "jobs"),
        ("            cmd_tb = QToolBar(", "toolbar"),
        ("            central = QWidget()", "central"),
        ("            self._refresh_toolbar_icons()\n            self.set_layout_mode", "icons"),
        ("                from pyquaddir_workspace_ui import install_workspace_ui", "extras"),
        ("    restore_without_focus = ", "show"),
        ("    status = app.exec()", "event_loop"),
        ("            super().showEvent(event)", "show_event"),
        ("            super().resizeEvent(event)", "resize_event"),
    ]:
        assert needle in code, needle
        indent = needle[:len(needle)-len(needle.lstrip())]
        code = code.replace(needle, indent + f"_mark('{event}')\n" + needle)
    code = code.replace("    status = app.exec()", "    Path(os.environ['PQ_TIMING']).write_text(json.dumps(_marks))\n    status = app.exec()")
    code = code.replace("    app = QApplication(sys.argv)", """    import faulthandler
    fp = open(os.environ["PQ_TIMING"]+".frames","w")
    faulthandler.dump_traceback_later(.3,repeat=True,file=fp)
    app = QApplication(sys.argv)
    from PyQt6.QtCore import QEvent, QObject
    class Events(QObject):
        def eventFilter(self, obj, event):
            if event.type() in (QEvent.Type.Show, QEvent.Type.Polish, QEvent.Type.Resize, QEvent.Type.PlatformSurface):
                _mark(str(int(event.type())) + type(obj).__name__)
            return False
    events = Events()
    app.installEventFilter(events)""").replace("    status = app.exec()", """    faulthandler.cancel_dump_traceback_later()
    fp.close()
    status = app.exec()""")
    code = code.replace("    app = QApplication(sys.argv)", """    class Traced(QApplication):
        def notify(self, receiver, event):
            t = _clock.perf_counter()
            r = super().notify(receiver, event)
            cost = int((_clock.perf_counter()-t)*1000)
            if cost > 60:
                _mark('delay_'+str(cost)+'_'+type(receiver).__name__+'_'+str(int(event.type())))
            return r
    app = Traced(sys.argv)""")
    if os.environ.get("GITHUB_EVENT_NAME") == "push":
        code = code.replace("    app.setFont(font)", "    font.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)\n    app.setFont(font)")
    else:
        code = code.replace("    win = QDirMainWindow()", "    win = QDirMainWindow()\n    win.setStyleSheet('')")
    candidate.write_text(code, encoding="utf8")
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
        if os.environ.get("GITHUB_EVENT_NAME") == "push" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted":
            subprocess.run(["pwsh","-NoProfile","-NonInteractive","-Command",
                            "Expand-Archive -LiteralPath $env:PQ_ZIP -DestinationPath $env:PQ_ROOT"],
                           check=True, env=dict(os.environ,PQ_ZIP=str(bundle),PQ_ROOT=str(tmp_path/"unpacked")))
        else:
            archive.extractall("\\\\?\\" + str(tmp_path/"unpacked"))
        exe = tmp_path/"unpacked"/"PyQuadDir.exe"
    timing = tmp_path / "timing.json"
    run = subprocess.run([sys.executable, ROOT/"tools"/"windows_smoke.py", exe],
                         check=True, capture_output=True, text=True, timeout=55, env=dict(os.environ, PQ_TIMING=str(timing)))
    qt, tk = [json.loads(line) for line in run.stdout.splitlines() if line.startswith("{")]
    with capsys.disabled():
        print(f"Windows ZIP | Qt {qt['window_ms']} ms | Tk {tk['window_ms']} ms | {qt['loaded_ms']}", flush=True)
    if timing.exists():
        with capsys.disabled():
            print("Phase profile", timing.read_text(), flush=True)
            print(Path(str(timing)+".frames").read_text()[-7000:], flush=True)
    assert qt["engine"] == "default" and qt["panes"] == tk["panes"] == 4
    assert qt["window_ms"] <= 3000, qt
