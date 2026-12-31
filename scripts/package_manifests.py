"""Write the Homebrew formula and the Scoop manifest of a release from the archives of its tag.

To try them before a release, serve archives that are named ``v1.2.3.tar.gz`` and ``v1.2.3.zip`` from a folder on this
computer, and give its address with ``--from`` and another folder for the two files with ``--out``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/zawstudiodev/zawstudioReelsKit"
NAME = "zawstudio-reels"
FORMULA = Path("packaging") / "homebrew" / f"{NAME}.rb"
MANIFEST = Path("packaging") / "scoop" / f"{NAME}.json"
DESCRIPTION = "Tools and agent skills for producing vertical 9:16 reels"
TAGS = f"{REPOSITORY}/archive/refs/tags"
TIMEOUT_S = 120


def archive(version: str, kind: str, source: str = TAGS) -> str:
    return f"{source}/v{version}.{kind}"


def checksum(url: str) -> str:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:
        return hashlib.sha256(response.read()).hexdigest()


def formula(version: str, sha256: str, source: str = TAGS) -> str:
    return f"""class ZawstudioReels < Formula
  desc "{DESCRIPTION}"
  homepage "{REPOSITORY}"
  url "{archive(version, "tar.gz", source)}"
  sha256 "{sha256}"
  license "MIT"

  depends_on "ffmpeg-full"
  depends_on "python@3.14"

  def install
    system Formula["python@3.14"].opt_bin/"python3.14", "-m", "venv", libexec
    system libexec/"bin/python", "-m", "pip", "install", "#{{buildpath}}[motion]"
    (bin/"reels").write_env_script libexec/"bin/reels", PATH: "#{{Formula["ffmpeg-full"].opt_bin}}:$PATH"
  end

  def caveats
    "Animated films also need Chromium: #{{opt_libexec}}/bin/playwright install chromium"
  end

  test do
    assert_match version.to_s, shell_output("#{{bin}}/reels version")
  end
end
"""


def manifest(version: str, sha256: str, source: str = TAGS) -> str:
    content = {
        "version": version,
        "description": DESCRIPTION,
        "homepage": REPOSITORY,
        "license": "MIT",
        "depends": ["ffmpeg", "python"],
        "url": archive(version, "zip", source),
        "hash": sha256,
        "extract_dir": f"zawstudioReelsKit-{version}",
        "installer": {
            "script": [
                'python -m venv "$dir\\venv"',
                '& "$dir\\venv\\Scripts\\python.exe" -m pip install "$dir[motion]"',
                'if ($LASTEXITCODE) { throw "pip could not install reels" }',
            ]
        },
        "bin": "venv\\Scripts\\reels.exe",
        "notes": 'Animated films also need Chromium: & "$dir\\venv\\Scripts\\playwright.exe" install chromium',
        "checkver": "github",
        "autoupdate": {
            "url": archive("$version", "zip", source),
            "extract_dir": "zawstudioReelsKit-$version",
        },
    }
    return json.dumps(content, indent=4) + "\n"


def write(version: str, tar_sha256: str, zip_sha256: str, root: Path = ROOT, source: str = TAGS) -> list[Path]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"the version {version} does not look like 1.2.3")
    files = {FORMULA: formula(version, tar_sha256, source), MANIFEST: manifest(version, zip_sha256, source)}
    for path, content in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(content, encoding="utf-8", newline="\n")
    return [root / path for path in files]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="released version, for example 1.2.3")
    parser.add_argument("--from", dest="source", default=TAGS, help="address of the folder with the two archives")
    parser.add_argument("--out", type=Path, default=ROOT, help="folder that gets the packaging/ files")
    args = parser.parse_args()
    version, source = args.version, args.source.rstrip("/")
    try:
        tar, zipped = (checksum(archive(version, kind, source)) for kind in ("tar.gz", "zip"))
        written = write(version, tar, zipped, args.out, source)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print("\n".join(path.as_posix() for path in written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
