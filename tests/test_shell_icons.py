"""Keep cold Windows file associations from starving other folder scans."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
import sys


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shell icons")
def test_busy_shell_falls_back_and_releases_scan_workers(monkeypatch):
    import pyquaddir_jobs as jobs

    entered, release, cancelled = Event(), Event(), Event()
    calls = []

    def slow_icon(ext):
        calls.append(ext)
        entered.set()
        assert release.wait(5)
        return ext

    monkeypatch.setattr(jobs, "_cached_shell_image", slow_icon)
    with ThreadPoolExecutor(max_workers=4) as pool:
        first = pool.submit(jobs.file_type_image, ".xlsx")
        try:
            assert entered.wait(2)
            others = [pool.submit(jobs.file_type_image, ext) for ext in (".md", ".json", ".txt")]
            assert all(future.result(timeout=1) is None for future in others)
            assert pool.submit(lambda: "search").result(timeout=1) == "search"
        finally:
            release.set()
        assert first.result(timeout=1) == ".xlsx"
    cancelled.set()
    assert jobs.file_type_image(".md", cancelled) is None
    assert jobs.file_type_image(".json") == ".json"
    assert calls == [".xlsx", ".json"]

