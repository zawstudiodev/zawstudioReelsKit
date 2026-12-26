"""Pack the kit with its own Python into one folder for Windows. winget and Scoop install this archive."""

from __future__ import annotations

import compileall
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from py_compile import PycInvalidationMode

PYTHON = "3.14.11"
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
PYTHON_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
SITE = "Lib/site-packages"
SEARCH_PATHS = f"python314.zip\n.\n{SITE}\nimport site\n"
LAUNCHER = "pip/_vendor/distlib/t64.exe"
SHEBANG = b"#!<launcher_dir>\\python\\python.exe\r\n"
START = "import sys\n\nfrom reelskit.cli.app import main\n\nsys.exit(main())\n"
RECEIPT = "reels-bundle.txt"
OLDEST_DATE = (1980, 1, 1, 0, 0, 0)


def download_python() -> bytes:
    with urllib.request.urlopen(PYTHON_URL, timeout=60) as response:
        content: bytes = response.read()
    if hashlib.sha256(content).hexdigest() != PYTHON_SHA256:
        raise SystemExit(f"{PYTHON_URL} is not the file with the SHA-256 in this script")
    return content


def add_packages(wheel: Path, site: Path) -> None:
    """Install the kit, its packages for animations and pip, all as files for Windows on any system."""
    target = ["--platform", "win_amd64", "--python-version", "3.14", "--only-binary=:all:"]
    command = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-compile"]
    subprocess.run([*command, *target, "--target", str(site), f"{wheel}[motion]", "pip"], check=True)
    for scripts in ("bin", "Scripts"):
        shutil.rmtree(site / scripts, ignore_errors=True)
    for origin in site.glob("reelskit-*.dist-info/direct_url.json"):
        origin.unlink()


def launcher(program: bytes) -> bytes:
    """Return ``reels.exe``: the launcher that pip uses for every command, with the Python in the folder next to it."""
    code = io.BytesIO()
    with zipfile.ZipFile(code, "w") as archive:
        archive.writestr(zipfile.ZipInfo("__main__.py", OLDEST_DATE), START)
    return program + SHEBANG + code.getvalue()


def compile_code(site: Path) -> None:
    """Compile now, so using the kit adds no files that an uninstaller does not know."""
    mode = PycInvalidationMode.UNCHECKED_HASH
    compileall.compile_dir(site, quiet=2, stripdir=site, invalidation_mode=mode, maxlevels=50)


def pack(folder: Path, archive: Path) -> None:
    """Write the same bytes for the same files, so the checksum does not depend on the time."""
    names = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())
    with zipfile.ZipFile(archive, "w") as packed:
        for name in names:
            entry = zipfile.ZipInfo(name, OLDEST_DATE)
            entry.compress_type = zipfile.ZIP_DEFLATED
            packed.writestr(entry, (folder / name).read_bytes(), compresslevel=9)


def fill(folder: Path, wheel: Path) -> None:
    """Keep Python in a folder of its own, because winget adds the folder of ``reels.exe`` to PATH."""
    python = folder / "python"
    with zipfile.ZipFile(io.BytesIO(download_python())) as archive:
        archive.extractall(python)
    add_packages(wheel, python / SITE)
    (python / "python314._pth").write_text(SEARCH_PATHS, encoding="ascii")
    (python / RECEIPT).write_text(
        "winget or Scoop keeps this folder. Update it with the same program.\n", encoding="ascii"
    )
    (folder / "reels.exe").write_bytes(launcher((python / SITE / LAUNCHER).read_bytes()))
    compile_code(python / SITE)


def build(wheel: Path) -> Path:
    version = re.fullmatch(r"reelskit-([^-]+)-py3-none-any\.whl", wheel.name)
    if version is None:
        raise SystemExit(f"{wheel.name} is not a wheel of the kit")
    archive = wheel.with_name(f"reelskit-{version[1]}-windows-x64.zip")
    with tempfile.TemporaryDirectory() as temporary:
        fill(Path(temporary), wheel.resolve())
        pack(Path(temporary), archive)
    return archive


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not Path(arguments[0]).is_file():
        print("usage: windows_package.py <wheel>", file=sys.stderr)
        return 2
    archive = build(Path(arguments[0]))
    print(f"{archive} ({os.path.getsize(archive) / 1_000_000:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
