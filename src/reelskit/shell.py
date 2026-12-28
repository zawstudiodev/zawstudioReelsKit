from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

_PLAIN = re.compile(r"[\w./\\:~+-]+")


def quoted(path: Path | str) -> str:
    """Write a path as one argument of a command that a message tells the user to run."""
    text = str(path)
    return text if _PLAIN.fullmatch(text) else f'"{text}"'


def open_file(path: Path) -> None:
    """Open a file with its default program and do not wait for it. Raises OSError when nothing can be started."""
    if sys.platform == "win32":
        os.startfile(path.resolve())
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen(
        [opener, str(path.resolve())],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
