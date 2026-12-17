"""Create and test the archive in a clean virtual environment on x64 Windows."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from importlib import metadata
from pathlib import Path

from lowgear import __version__

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = ROOT / "dist" / "Lowgear-Windows-x64.zip"


def notices(folder: Path) -> None:
    """Include notices supplied with the interpreter and installed distributions."""
    folder.mkdir(exist_ok=True)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python.txt")
    packages = []
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        if name.lower() == "lowgear":
            continue
        packages.append(f"{name} {dist.version}")
        for file in dist.files or ():
            if not file.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE")):
                continue
            source = Path(dist.locate_file(file))
            if not source.is_file() or source.suffix in (".py", ".pyc"):
                continue
            entry = folder / name / file.name
            entry.parent.mkdir(exist_ok=True)
            if entry.exists() and entry.read_bytes() != source.read_bytes():
                entry = entry.with_name(f"{len(list(entry.parent.iterdir()))}-{entry.name}")
            shutil.copyfile(source, entry)
    (folder / "build-environment.txt").write_text("\n".join(sorted(packages)) + "\n", encoding="utf-8")


def verify(archive: Path) -> None:
    """Test the extracted bits without source imports or a Python installation on PATH."""
    with tempfile.TemporaryDirectory(prefix="Lowgear 测试 ") as tmp:
        work = Path(tmp)
        with zipfile.ZipFile(archive) as z:
            z.extractall(work)
        folder = work / "Lowgear"
        env = {k: v for k, v in os.environ.items() if k.upper() in {
            "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "COMSPEC",
        }}
        env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
        cli = folder / "lowgear-cli.exe"
        options = dict(cwd=work, env=env, timeout=60, check=True)
        version = subprocess.check_output([cli, "--version"], cwd=work, env=env, timeout=30)
        if version.decode().strip() != f"lowgear {__version__}":
            raise RuntimeError("Unexpected CLI version")
        subprocess.run([cli, "demo", "--out", "Demo reports"], **options)
        traces = list((work / "Demo reports").glob("*/trace.jsonl"))
        if len(traces) != 1 or not traces[0].with_name("report.html").is_file():
            raise RuntimeError("Incomplete CLI demo")
        events = [json.loads(line) for line in traces[0].read_text(encoding="utf-8").splitlines()]
        if events[0]["backend"] != "simulated" or events[-1]["status"] != "finished":
            raise RuntimeError("The offline demo did not finish")
        try:
            subprocess.run([folder / "Lowgear.exe", "--self-test"], **options)
        except subprocess.CalledProcessError:
            if (work / "desk-check-error.txt").is_file():
                print((work / "desk-check-error.txt").read_text(encoding="utf-8"))
            raise
    print("Verified the GUI, CLI and offline reports from the extracted Windows ZIP.")


def main() -> None:
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"} or sys.maxsize < 2**32:
        raise SystemExit("Use a Windows x64 Python build.")
    build = ROOT / "build" / "bundle"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath",
                    build, HERE / "lowgear.spec"], cwd=ROOT, check=True)
    app = build / "Lowgear"
    for file in (ROOT / "LICENSE", HERE / "START-HERE.txt"):
        shutil.copyfile(file, app / file.name)
    notices(app / "licenses")
    ARCHIVE.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(app.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(build))
    verify(ARCHIVE)


if __name__ == "__main__":
    main()
