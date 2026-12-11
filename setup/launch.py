"""Prepare an isolated Python installation and open the PyQuadDir desktop window."""

import contextlib
from datetime import datetime
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import venv


@contextlib.contextmanager
def install_lock(path):
    """Serialize first-run installs and release the lock even if execution ends."""
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield


def main():
    root = Path(__file__).resolve().parents[1]
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    logfile = logs / f"run_{stamp}.log"
    env_dir = root / ".venv"
    interpreter = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    requirements = root / "requirements.lock.txt"
    if not requirements.is_file():
        requirements = root / "requirements.txt"

    with logfile.open("w", encoding="utf-8", buffering=1) as output:
        def run(command):
            with subprocess.Popen(
                command, cwd=root, stdin=None, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            ) as process:
                for line in process.stdout:
                    print(line, end="")
                    output.write(line)
                return process.wait()

        try:
            if sys.version_info < (3, 11):
                raise RuntimeError("Python 3.11 이상이 필요합니다.")
            print(f"PyQuadDir · {logfile.name}", flush=True)
            output.write("PyQuadDir launch\n")
            with install_lock(logs / "dependency-install.lock"):
                if not interpreter.is_file():
                    output.write("Creating .venv\n")
                    venv.EnvBuilder(with_pip=True).create(env_dir)
                installed = env_dir / ".requirements.sha256"
                digest = sha256(requirements.read_bytes()).hexdigest()
                if not installed.is_file() or installed.read_text("ascii").strip() != digest:
                    code = run([str(interpreter), "-m", "pip", "install", "-r", str(requirements)])
                    if code:
                        return code
                    installed.write_text(digest + "\n", encoding="ascii")
            output.write("Opening desktop window\n")
            code = run([str(interpreter), "-B", str(root / "pyquaddir.py"), *sys.argv[1:]])
            output.write(f"Exit {code}\n")
            return code
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            print(error, file=sys.stderr)
            output.write(f"{type(error).__name__}: {error}\n")
            return 1


if __name__ == "__main__":
    sys.exit(main())
