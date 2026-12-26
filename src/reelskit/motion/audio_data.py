"""Gives the page of an animated film the values of its sound."""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.motion.access import project_folder
from reelskit.motion.spec import MotionSpec
from reelskit.project.used_assets import WEB_TYPES, linked_files
from reelskit.sound.levels import STEPS_PER_S

FILE_NAME = "audio-data.json"
_USE = re.compile(r"\baudio\b")


def uses_sound(page: str, root: Path) -> bool:
    """Tell whether the page or a script behind it names ``audio``. Other films do not wait for the measurement."""
    for file in {root / page, *linked_files([root / page], root)}:
        if file.suffix.lower() in WEB_TYPES:
            with suppress(OSError):
                if _USE.search(file.read_text(encoding="utf-8", errors="replace")):
                    return True
    return False


def _save(data: str, project: Path) -> None:
    with replacing(project / "out" / FILE_NAME) as target:
        target.write_text(f"{data}\n", encoding="utf-8", newline="\n")


def page_script(spec: MotionSpec, root: Path, compose: Callable[[Path], Path | None]) -> str:
    """Return the script with the values for ``film.audio()``, and save them in ``out/`` for the author.

    ``compose`` saves the finished sound of the film in the file that it gets, or returns None for a silent film. It is
    not called for a page that never asks for the sound. Such a page gets no script.
    """
    if not uses_sound(spec.page, root):
        return ""
    with tempfile.TemporaryDirectory(prefix="reels-audio-", ignore_cleanup_errors=True) as folder:
        from reelskit.sound import envelopes

        sound = compose(Path(folder) / "score.wav")
        curves = envelopes.silence() if sound is None else envelopes.measure(sound, spec.duration)
    data = json.dumps({"rate": STEPS_PER_S, **curves}, separators=(",", ":"))
    if (project := project_folder(root, spec.page)) is not None:
        _save(data, root / project)
    return f"window.filmAudio = {data};"
