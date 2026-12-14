"""Verify the original runtime and the viewer modules from the same pinned Qt wheels."""
import hashlib
import json
import os
from pathlib import Path
from io import BytesIO
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED
from PyInstaller.archive.readers import CArchiveReader

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo))
from pyquaddir_version import APP_VERSION

os.chdir(repo)
reference = Path(sys.argv[1]).resolve()
out = Path("dist")
exe = out / "PyQuadDir.exe"
prefix = f"PyQuadDir-v{APP_VERSION}"
base = "https://github.com/shinjaehyun20/PyQuadDir/releases/download/v3.3.0/"
legacy = "PyQuadDir-v3.3.0-sources.zip"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(path, sha):
    if digest(path) != sha:
        raise ValueError(f"Unverified dependency archive {path.name}")


def pack():
    sources = reference / legacy
    binary = reference / "PyQuadDir-v3.3.0-Windows-x64.zip"
    verify(sources, "4ac4411460b4badbf790798d3517ac6fe583885db37d960f8e82f5081d196499")
    verify(binary, "055d30935496363ce7f3e5139b94efadb1b009f0ccc1b9be976fc38793f8703b")
    with ZipFile(sources) as original:
        manifest = json.loads(original.read("source-manifest.json"))
        for row in manifest["upstream_sources"]:
            with original.open("upstream/" + row["filename"]) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != row["sha256"]:
                    raise ValueError(row["filename"])

    print(f"Verified {len(manifest['upstream_sources'])} upstream sources")
    manifest.update(application_version=APP_VERSION,
                    application_code_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                    dependency_source_archive=base + legacy,
                    dependency_source_sha256=digest(sources))
    current = CArchiveReader(str(exe))
    members = {n for n in current.toc if n.lower().endswith((".dll", ".pyd"))}
    original_members = set(manifest["runtime_native_members"])
    # QtPdfWidgets depends on QtNetwork. Verify the new files against the
    # installed wheels' RECORDs as well as their bytes inside the executable.
    from importlib.metadata import distribution
    import base64
    extra = {}
    for package_name, version, paths in [
        ("PyQt6", "6.11.0", ["QtNetwork.pyd", "QtPdf.pyd", "QtPdfWidgets.pyd"]),
        ("PyQt6-Qt6", "6.11.2", ["Qt6/bin/Qt6PdfWidgets.dll",
            "Qt6/plugins/networkinformation/qnetworklistmanager.dll",
            "Qt6/plugins/tls/qcertonlybackend.dll", "Qt6/plugins/tls/qopensslbackend.dll",
            "Qt6/plugins/tls/qschannelbackend.dll"]),
    ]:
        wheel = distribution(package_name)
        if wheel.version != version:
            raise ValueError(f"Unexpected {package_name} version")
        records = {str(f): f for f in wheel.files}
        for path in paths:
            name = "PyQt6/" + path
            record = records[name]
            member = name.replace("/", "\\")
            value = hashlib.sha256(current.extract(member)).digest()
            if (record.hash.mode != "sha256" or base64.urlsafe_b64encode(value).rstrip(b"=").decode() != record.hash.value
                    or value.hex() != digest(record.locate())):
                raise ValueError(f"Unexpected viewer module: {name}")
            extra[member] = value.hex()
    manifest["viewer_module_sha256"] = extra
    # Pinned CPython 3.11.9 Windows x64 SQLite extension and SQLite 3.45.1.
    sqlite = {
        "_sqlite3.pyd": "ff6a2a2f38b21b7784f97d604c99961d8c07ef455f7908110a4e893835d42b76",
        "sqlite3.dll": "314bba62f4a1628b986afc94c09dc29cdaf08210eae469440fbf46bcdb86d3fd",
    }
    for member, expected in sqlite.items():
        verify(Path(sys.base_prefix) / "DLLs" / member, expected)
        if hashlib.sha256(current.extract(member)).hexdigest() != expected:
            raise ValueError(f"Unexpected search module: {member}")
    manifest["sqlite_runtime_sha256"] = sqlite
    manifest["runtime_native_members"] = sorted(members)
    if members != original_members | set(extra) | set(sqlite):
        raise ValueError("Native member drift. Review sources and notices.")
    with ZipFile(binary) as old:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            previous = CArchiveReader(old.extract("PyQuadDir.exe", tmp))
            changed = [n for n in original_members if previous.extract(n) != current.extract(n)]
            if changed:
                raise ValueError(f"Native binary changed: {changed}")
    print(f"Verified {len(members)} native binaries")
    portable = out / "PyQuadDir"
    launcher = portable / exe.name
    runtime = portable / "_internal"
    internal = {str(p.relative_to(runtime)): p for p in runtime.rglob("*") if p.is_file()}
    boot = CArchiveReader(str(launcher))
    if set(internal) | set(boot.toc) != set(current.toc) or set(internal) & set(boot.toc):
        raise ValueError("Portable contents do not match the standalone build")
    for name in current.toc:
        expected = current.extract(name)
        actual = internal[name].read_bytes() if name in internal else boot.extract(name)
        if name == "base_library.zip":
            # Different ZIP timestamps are fine. Check every Python module.
            with ZipFile(BytesIO(expected)) as first, ZipFile(BytesIO(actual)) as second:
                if (sorted(first.namelist()) == sorted(second.namelist()) and
                        all(first.read(n) == second.read(n) for n in first.namelist())):
                    continue
        if actual != expected:
            raise ValueError(f"Portable file differs from the standalone build: {name}")
    manifest["portable_launcher_sha256"] = digest(launcher)
    manifest["standalone_exe_sha256"] = digest(exe)
    print(f"Verified {len(current.toc)} portable members")
    metadata = json.dumps(manifest, indent=2, ensure_ascii=False)
    instructions = f"""PyQuadDir v{APP_VERSION} · Windows x64
ZIP 전체를 풀고 PyQuadDir.exe를 실행하세요. _internal 폴더를 실행 파일 옆에 유지하세요. Microsoft Visual C++ v14 x64 14.44.35211.0 이상이 필요합니다.
https://aka.ms/vc14/vc_redist.x64.exe
바로가기는 setup/setup_desktop.ps1로 설치할 수 있습니다.
자체 코드에는 MIT, PyQt6가 포함된 배포본에는 GPLv3 및 각 구성 요소의 라이선스가 적용됩니다.
앱 소스와 빌드 절차는 {prefix}-sources.zip에 있습니다.
https://github.com/shinjaehyun20/PyQuadDir/releases/download/v{APP_VERSION}/{prefix}-sources.zip
구성 요소의 소스는 source-manifest.json에 기재된 개별 주소에서 받거나 아래 보존본의 upstream/에서 꺼내세요.
{base + legacy}
"""
    bundle = out / f"{prefix}-Windows-x64.zip"
    src = out / f"{prefix}-sources.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED) as archive, ZipFile(binary) as old:
        archive.write(launcher, exe.name)
        for path in sorted(internal.values()):
            archive.write(path, path.relative_to(portable).as_posix())
        for member in old.namelist():
            if member.startswith("licenses/"):
                archive.writestr(member, old.read(member))
        archive.write("LICENSE", "LICENSE-PyQuadDir.txt")
        archive.writestr("README.txt", instructions)
        archive.writestr("source-manifest.json", metadata)
        for f in ("setup/setup_desktop.ps1", "setup/remove_shortcuts.ps1"):
            archive.write(f)
        definitions = json.loads(Path("setup/shortcuts.json").read_text("utf-8-sig"))
        definitions[0]["target"] = exe.name
        archive.writestr("setup/shortcuts.json", json.dumps(definitions, ensure_ascii=False))

    with ZipFile(src, "w", ZIP_DEFLATED) as archive:
        tracked = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
        for name in tracked:
            if name and (name.endswith((".py", ".toml", ".bat", ".sh", ".ps1", ".txt", ".json", ".yml"))
                         or name in ("LICENSE", "README.md", "docs/RELEASING.md", "CONTRIBUTING.md",
                                     f"docs/releases/v{APP_VERSION}.md", "docs/TERMS.md", "docs/WORKSPACE.md", "docs/ARCHITECTURE.md", "SECURITY.md", "STATUS.md",
                                     "CHANGELOG.md", "docs/BASELINE.md", "assets/social-preview-banner.png")
                         or name.startswith("docs/bench/")):
                archive.write(name, prefix + "/" + name)
        archive.writestr("source-manifest.json", metadata)
        archive.writestr("README.txt", instructions)
    if src.stat().st_size >= 5_000_000:
        raise ValueError("Unexpected source package size")
    for p in [src, bundle]:
        with ZipFile(p) as archive:
            if archive.testzip():
                raise ValueError(p)
    sums = out / "SHA256SUMS.txt"
    sums.write_text("".join(f"{digest(p)}  {p.name}\n" for p in (exe, bundle, src)), encoding="ascii")
    print(sums.read_text())


if __name__ == "__main__":
    pack()
