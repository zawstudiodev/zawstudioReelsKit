from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from support import ROOT

SYSTEM_FONTS = (
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def run(*command: str | Path, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    environment = os.environ | {"PYTHONUTF8": "1"}
    return subprocess.run(
        list(map(str, command)), cwd=cwd, env=environment, capture_output=True, encoding="utf-8", check=False
    )


def raw_picture(file: Path, moment: float, size: tuple[int, int], crop: str = "") -> bytes:
    """Return one frame as gray pixels, optionally cropped with an ffmpeg expression such as ``iw:200:0:800``."""
    filters = f"{f'crop={crop},' if crop else ''}scale={size[0]}:{size[1]},format=gray"
    command = ["ffmpeg", "-v", "error", "-ss", str(moment), "-i", str(file)]
    command += ["-frames:v", "1", "-vf", filters, "-f", "rawvideo", "-"]
    return subprocess.run(command, capture_output=True, check=True).stdout


def probe(file: Path) -> dict[str, dict[str, Any]]:
    """Return the streams of a media file by type."""
    result = run("ffprobe", "-v", "error", "-show_streams", "-of", "json", file)
    return {stream["codec_type"]: stream for stream in json.loads(result.stdout)["streams"]}


class LiveTestCase(unittest.TestCase):
    """Runs the real command line in an empty workspace. Films are kept when REELS_LIVE_OUTPUT is set."""

    def setUp(self) -> None:
        temporary = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="reels-live-")))
        kept = os.environ.get("REELS_LIVE_OUTPUT")
        self.root = Path(kept) / self.id().rsplit(".", 1)[-1] if kept else temporary
        self.root.mkdir(parents=True, exist_ok=True)

    def reels(self, *arguments: str | Path, code: int = 0) -> str:
        result = run(sys.executable, "-m", "reelskit", *arguments, cwd=self.root)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        self.assertNotIn("Traceback", output)
        return output

    def write(self, name: str, content: str | dict[str, Any]) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return path

    def font(self) -> str:
        source = next((Path(name) for name in SYSTEM_FONTS if Path(name).is_file()), None)
        if source is None:
            self.fail("no system font was found")
        target = self.root / "work/assets/fonts/Test.ttf"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return target.relative_to(self.root).as_posix()
