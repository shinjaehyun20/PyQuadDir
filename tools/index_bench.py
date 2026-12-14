"""Compare the same literal name query with and without a prepared index."""
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pyquaddir_index import build, lookup
from pyquaddir_search import search


def measure(folder, term, rounds=5):
    stop = Event()
    with TemporaryDirectory() as scratch:
        db = Path(scratch) / ".pyquaddir-index.sqlite3"
        t = perf_counter()
        project = build(db, folder, False, stop, lambda _: None)
        print("files", project.total, "build_ms", round(1000 * (perf_counter() - t), 1))
        regular, quick = [], []
        for _ in range(rounds):
            a, b = [], []
            t = perf_counter()
            search(folder, [], {"name": term}, None, set(), stop,
                   lambda msg: a.extend(row[0] for row in msg[0]), details=True)
            regular.append(1000 * (perf_counter() - t))
            t = perf_counter()
            lookup(db, project, term, "name", stop, lambda rows: b.extend(row[0] for row, _ in rows))
            quick.append(1000 * (perf_counter() - t))
            assert sorted(a) == sorted(b) and a, (len(a), len(b))
        print("matched", len(b), "rounds", rounds, "scan_median_ms", round(median(regular), 2),
              "index_median_ms", round(median(quick), 2))


if __name__ == "__main__":
    measure(str(Path(sys.argv[1]).resolve(strict=True)), sys.argv[2])
