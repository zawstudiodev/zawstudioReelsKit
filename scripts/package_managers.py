"""Write the files for Homebrew, Scoop and winget from the built files of one version."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from string import Template
from typing import Any, NamedTuple

TEMPLATES = Path(__file__).resolve().parents[1] / "installers"
RELEASES = "https://github.com/zawstudiodev/zawstudioReelsKit/releases/download"
FORMULA = "reelskit.rb"
OWN_FORMULAS = ("numpy", "scipy")


class Resource(NamedTuple):
    name: str
    url: str
    sha256: str


def only(folder: Path, pattern: str) -> Path:
    found = sorted(folder.glob(pattern))
    if len(found) != 1:
        raise SystemExit(f"{folder} has to hold one {pattern}, but it holds {len(found)}")
    return found[0]


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def resolve(wheel: Path) -> str:
    """Ask pip which packages an animation needs on macOS. It installs nothing."""
    target = ["--platform", "macosx_15_0_arm64", "--python-version", "3.14", "--only-binary=:all:"]
    command = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--dry-run"]
    command += ["--ignore-installed", "--target", "unused", "--report", "-", *target, f"{wheel.resolve()}[motion]"]
    return subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def resource(entry: dict[str, Any]) -> Resource:
    download = entry["download_info"]
    return Resource(entry["metadata"]["name"], download["url"], download["archive_info"]["hashes"]["sha256"])


def resources(report: str) -> list[Resource]:
    """Return the packages that Homebrew does not have, with the checksums that PyPI names."""
    found = [resource(entry) for entry in json.loads(report)["install"] if not entry["is_direct"]]
    return sorted(package for package in found if package.name.lower() not in OWN_FORMULAS)


def as_ruby(packages: list[Resource]) -> str:
    return "".join(
        f'  resource "{package.name}" do\n'
        f'    url "{package.url}", using: :nounzip\n'
        f'    sha256 "{package.sha256}"\n'
        "  end\n\n"
        for package in packages
    )


def write(folder: Path, out: Path, address: str) -> list[Path]:
    """Fill in the templates. ``address`` is the place of the built files, the release on GitHub by default."""
    wheel = only(folder, "reelskit-*-py3-none-any.whl")
    version = wheel.name.split("-")[1]
    archive = only(folder, f"reelskit-{version}-windows-x64.zip")
    base = address or f"{RELEASES}/v{version}"
    values = {
        "version": version,
        "wheel_url": f"{base}/{wheel.name}",
        "wheel_sha256": sha256(wheel),
        "windows_url": f"{base}/{archive.name}",
        "windows_sha256": sha256(archive),
        "resources": as_ruby(resources(resolve(wheel))).removesuffix("\n"),
    }
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for template in sorted(TEMPLATES.iterdir()):
        text = Template(template.read_text(encoding="utf-8")).substitute(values)
        written.append(out / template.name)
        written[-1].write_text(text, encoding="utf-8", newline="\n")
    return written


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="folder with the wheel and the archive for Windows")
    parser.add_argument("--out", type=Path, help="folder for the files (default: the same folder)")
    parser.add_argument("--address", default="", help="web address of the folder (default: the release on GitHub)")
    options = parser.parse_args(arguments)
    for path in write(options.folder, options.out or options.folder, options.address):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
