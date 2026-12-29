"""Write the Homebrew formula and the Scoop manifest of a release from the archives of its tag."""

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
TIMEOUT_S = 120


def archive(version: str, kind: str) -> str:
    return f"{REPOSITORY}/archive/refs/tags/v{version}.{kind}"


def checksum(url: str) -> str:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:
        return hashlib.sha256(response.read()).hexdigest()


def formula(version: str, sha256: str) -> str:
    return f"""class ZawstudioReels < Formula
  desc "{DESCRIPTION}"
  homepage "{REPOSITORY}"
  url "{archive(version, "tar.gz")}"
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


def manifest(version: str, sha256: str) -> str:
    content = {
        "version": version,
        "description": DESCRIPTION,
        "homepage": REPOSITORY,
        "license": "MIT",
        "depends": ["ffmpeg", "python"],
        "url": archive(version, "zip"),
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
            "url": archive("$version", "zip"),
            "extract_dir": "zawstudioReelsKit-$version",
        },
    }
    return json.dumps(content, indent=4) + "\n"


def write(version: str, tar_sha256: str, zip_sha256: str, root: Path = ROOT) -> list[Path]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"the version {version} does not look like 1.2.3")
    files = {FORMULA: formula(version, tar_sha256), MANIFEST: manifest(version, zip_sha256)}
    for path, content in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(content, encoding="utf-8", newline="\n")
    return [root / path for path in files]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="released version, for example 1.2.3")
    version = parser.parse_args().version
    try:
        written = write(version, checksum(archive(version, "tar.gz")), checksum(archive(version, "zip")))
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print("\n".join(path.relative_to(ROOT).as_posix() for path in written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
