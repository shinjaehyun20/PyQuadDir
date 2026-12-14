"""Launch on a private desktop locally and the login desktop of a hosted CI VM."""
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import win32api
import win32con
import win32event
import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pyquaddir_version import APP_VERSION

u = c.WinDLL("user32", use_last_error=True)
callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
u.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, c.c_void_p, w.DWORD, w.DWORD, c.c_void_p]
u.CreateDesktopW.restype = w.HANDLE
u.EnumDesktopWindows.argtypes = [w.HANDLE, callback, w.LPARAM]
u.CloseDesktop.argtypes = [w.HANDLE]


def smoke(program, tk=False, *, hosted=False):
    profile = Path(tempfile.mkdtemp(prefix="pq-native-"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QT_", "QDIR_"))}
    if hosted:
        if os.environ.get("GITHUB_EVENT_NAME") == "push":
            env["QT_QPA_PLATFORM"] = "windows:fontengine=gdi"
        else:
            env["QT_STYLE_OVERRIDE"] = "Fusion"
    name = "pq" + uuid.uuid4().hex
    if hosted:
        if not (os.environ.get("GITHUB_ACTIONS") == "true" and
                os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"):
            raise RuntimeError("Only a disposable GitHub-hosted VM may use the login desktop")
        u.GetThreadDesktop.restype = w.HANDLE
        desktop = u.GetThreadDesktop(win32api.GetCurrentThreadId())
    else:
        desktop = u.CreateDesktopW(name, None, None, 0, 0x1ff, None)
    if not desktop:
        raise c.WinError(c.get_last_error())
    proc = None
    try:
        startup = win32process.STARTUPINFO()
        if not hosted:
            startup.lpDesktop = name
        args = [str(program), "--profile-dir", str(profile)]
        if tk:
            args += ["--engine", "tk", "--self-test-gui"]
        clock = time.perf_counter
        t = clock()
        proc, thread, pid, _ = win32process.CreateProcess(
            str(program), subprocess.list2cmdline(args), None, None, False,
            win32con.CREATE_UNICODE_ENVIRONMENT, env, str(program.parent), startup)
        thread.Close()
        observed = set()
        loaded = {}
        pending = {"python311.dll", "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll",
                   "qwindows.dll", "QtWidgets.pyd"}
        next_sample = t
        main = []
        last_sample = set()

        @callback
        def inspect(hwnd, _):
            if hosted and win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
                return True
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                cls = win32gui.GetClassName(hwnd)
                observed.add(cls)
                if title.startswith(f"PyQuadDir Desktop Explorer v{APP_VERSION}"):
                    main.append(hwnd)
            return True

        while clock() - t < 15 and win32event.WaitForSingleObject(proc, 0) != 0:
            u.EnumDesktopWindows(desktop, inspect, 0)
            if main:
                break
            if clock() >= next_sample:
                next_sample = clock() + .075
                try:
                    for module in win32process.EnumProcessModules(proc):
                        if module in last_sample:
                            continue
                        last_sample.add(module)
                        filename = os.path.basename(win32process.GetModuleFileNameEx(proc, module))
                        if filename in pending or clock() - t > .55:
                            pending.discard(filename)
                            loaded[filename] = round((clock() - t)*1000)
                except win32api.error:
                    pass  # Process loader is still initializing.
            time.sleep(.005)
        start = round((clock() - t)*1000, 2)
        assert main, (observed, win32process.GetExitCodeProcess(proc))
        if not tk:
            time.sleep(.65)
            u.EnumDesktopWindows(desktop, inspect, 0)
            win32gui.PostMessage(main[0], win32con.WM_CLOSE, 0, 0)
        t = clock()
        assert win32event.WaitForSingleObject(proc, 8000) == 0
        stop = round((clock() - t)*1000, 2)
        assert win32process.GetExitCodeProcess(proc) == 0
        state = json.loads((profile / ".qdir_session.json").read_text(encoding="utf8"))
        result = dict(engine="tk" if tk else "default", window_ms=start, close_ms=stop, loaded_ms=loaded,
                      layout=state["layout_mode"], panes=len(state["pane_tabs"]), classes=sorted(observed))
        print(json.dumps(result), flush=True)
        assert not observed.intersection({"ConsoleWindowClass", "#32770"})
        assert result["panes"] == 4
        if not tk:
            assert result["layout"] == "quad"
    finally:
        if proc:
            if win32event.WaitForSingleObject(proc, 0) != 0:
                win32api.TerminateProcess(proc, 1)
            proc.Close()
        if not hosted:
            u.CloseDesktop(desktop)


if __name__ == "__main__":
    program = Path(sys.argv[1]).resolve(strict=True)
    hosted = "--hosted-desktop" in sys.argv[2:]
    smoke(program, hosted=hosted)
    smoke(program, True, hosted=hosted)
