from __future__ import annotations

import math
import threading
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from reelskit.motion.access import film_access
from reelskit.motion.clips import read_cut
from reelskit.motion.render import clip_folder_of
from reelskit.motion.spec import MotionSpec

SCALE = 2 / 3
UNREADABLE = "the film page sent a list of video clips that cannot be read"


def _checked(clip: dict[str, Any]) -> dict[str, Any]:
    """Convert the values that become part of an ffmpeg command, because any code in the page can send this list."""
    start, speed = float(clip["from"]), float(clip["speed"])
    if not (math.isfinite(start) and math.isfinite(speed) and speed > 0):
        raise ValueError(UNREADABLE)
    values = {"name": str(clip["name"]), "path": str(clip["path"]), "from": start, "speed": speed}
    return clip | values | {"pictures": [int(number) for number in clip["pictures"]]}


class ClipStore:
    """Keeps the pictures of the video clips until the page shows other ones, so a reload does not cut them again."""

    def __init__(self, root: Path, check: Callable[[], None]) -> None:
        self._root = root
        self._check = check
        self._turn = threading.Lock()
        self._folder = ExitStack()
        self._content: object = None
        self._address = ""

    def address(self, spec: MotionSpec, listed: Any) -> str:
        """Return the address of the folder with the pictures of these clips."""
        try:
            clips = [_checked(clip) for clip in listed]
        except KeyError, TypeError:
            raise ValueError(UNREADABLE) from None
        with self._turn:
            content = self._describe(spec, clips)
            if content != self._content:
                self._empty()
                folder = clip_folder_of(spec, self._root, SCALE, clips, self._check)
                self._address = self._folder.enter_context(folder)
                self._content = content
            return self._address

    def close(self) -> None:
        with self._turn:
            self._empty()

    def _describe(self, spec: MotionSpec, clips: list[dict[str, Any]]) -> object:
        access = film_access(self._root, spec.page, spec.allow_folders)
        cuts = [read_cut(clip, access, spec.fps) for clip in clips]
        return cuts, [cut.file.stat().st_mtime_ns for cut in cuts]

    def _empty(self) -> None:
        self._content = None
        self._folder.close()
