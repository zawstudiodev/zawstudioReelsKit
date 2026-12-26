from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit
from uuid import uuid4

from reelskit.delivery.settings import Settings
from reelskit.motion.access import Refused
from reelskit.preview.board import Board
from reelskit.preview.clip_store import ClipStore
from reelskit.preview.films import Media, PageFilm, TextFilm, open_film, sets_fps
from reelskit.preview.studio import Studio
from reelskit.preview.watcher import Watcher
from reelskit.project.timeline import finished_film
from reelskit.schema import SpecError
from reelskit.standards import SAFE_MARGIN

LOOK_PAUSE_S = 0.25
LOOK_SHARE = 4
BROWSER_ICON = "favicon.ico"


def _load_problem(path: str, error: FileNotFoundError | Refused) -> str:
    """Use the words of a render for a file that the film page cannot have."""
    if isinstance(error, Refused):
        return f"cannot load {path} (status {HTTPStatus.FORBIDDEN}): {error}"
    return f"cannot load {path} (status {HTTPStatus.NOT_FOUND})"


def _json_problem(file: Path) -> str:
    """Say what is wrong in a JSON file, because the browser hides that from the page which imports it."""
    try:
        json.loads(file.read_bytes())
    except ValueError as error:
        return f"invalid JSON: {error}"
    return ""


class Session:
    """One open preview: it follows the files of the film and keeps the facts for the page.

    ``version`` counts the readings of the project, and ``media`` is the version whose sound or draft is ready. A
    project that cannot be read leaves the last good film on the page, together with the problems.
    """

    def __init__(self, project: Path, root: Path, folder: Path, save_frame: Callable[[float], Path]) -> None:
        self.board = Board()
        self._project = project
        self._root = root
        self._folder = folder
        self._save_frame = save_frame
        self._closed = threading.Event()
        self._drawing = threading.Lock()
        self._telling = threading.Lock()
        self._version = self._ordered = 0
        self._file_problems: list[str] = []
        self._watcher = Watcher(project, root)
        self._film, settings = open_film(project, root)
        self._studio = Studio(folder, self._show_media)
        self._clips = ClipStore(root, self._require_open)
        self.board.tell(session=uuid4().hex, name=finished_film(project).stem, media=0, note="")
        self._show_film(settings, plays=True)
        self._watching = threading.Thread(target=self._watch, daemon=True)
        self._watching.start()

    def close(self) -> None:
        self._closed.set()
        self._watching.join()
        self._studio.close()
        self._clips.close()

    def page_film(self) -> PageFilm:
        film = self._film
        if not isinstance(film, PageFilm):
            raise FileNotFoundError("a text film has no page")
        return film

    def find(self, address: str) -> Path:
        """Return the file that the film page asks for. The preview shows why it cannot have it."""
        path = unquote(urlsplit(address).path).lstrip("/")
        try:
            file = self.page_film().access.find(address)
        except (FileNotFoundError, Refused) as error:
            if path != BROWSER_ICON:
                self._add_file_problem(_load_problem(path, error))
            raise
        if file.suffix == ".json" and (problem := _json_problem(file)):
            self._add_file_problem(f"{path}: {problem}")
        return file

    def media(self, number: int) -> bytes:
        file = self._studio.file(number)
        if file is None:
            raise FileNotFoundError(f"there is no sound or draft {number}")
        return file.read_bytes()

    def frame(self, number: int) -> bytes:
        """Draw one frame of a text film, one at a time."""
        film = self._film
        if not isinstance(film, TextFilm):
            raise ValueError("the page of an animated film draws its own frames")
        with self._drawing:
            target = self._folder / "frame.png"
            film.save_frame(min(max(number, 0), film.frames - 1), target)
            return target.read_bytes()

    def save_frame(self, number: int) -> str:
        film = self._film
        return self._save_frame(min(max(number, 0), film.frames - 1) / film.fps).as_posix()

    def clip_folder(self, listed: Any) -> str:
        return self._clips.address(self.page_film().spec, listed)

    def _require_open(self) -> None:
        if self._closed.is_set():
            raise RuntimeError("the preview has ended")

    def _add_file_problem(self, problem: str) -> None:
        with self._telling:
            if problem not in self._file_problems:
                self._file_problems.append(problem)
                self.board.tell(file_problems=tuple(self._file_problems))

    def _watch(self) -> None:
        """Look for changes. A project with many files gets longer pauses, so that the search never fills the time."""
        changed: set[Path] = set()
        pause = LOOK_PAUSE_S
        while not self._closed.wait(pause):
            started = time.perf_counter()
            changed |= self._watcher.changes()
            if changed and self._take(changed):
                changed = set()
            pause = max(LOOK_PAUSE_S, LOOK_SHARE * (time.perf_counter() - started))

    def _take(self, changed: set[Path]) -> bool:
        """Read the project again and tell whether that worked. Until it does, the changes add up."""
        result = finished_film(self._project)
        if changed == {result} and self._studio.file(self._ordered) != result:
            return True
        fps = None if any(sets_fps(self._project, file) for file in changed) else self._film.fps
        try:
            self._film, settings = open_film(self._project, self._root, fps)
        except (OSError, RuntimeError, ValueError) as error:
            self.board.tell(problems=error.problems if isinstance(error, SpecError) else [str(error)])
            return False
        self._show_film(settings, plays=self._film.plays(changed))
        return True

    def _show_film(self, settings: Settings, plays: bool) -> None:
        film, zones = self._film, settings.platform.zones
        width, height = film.size
        facts: dict[str, object] = {
            "kind": film.kind,
            "page": quote(Path(film.spec.page).as_posix()) if isinstance(film, PageFilm) else "",
            "frames": film.frames,
            "fps": film.fps,
            "width": width,
            "height": height,
            "zones": {"top": zones.top, "bottom": zones.bottom, "side": SAFE_MARGIN},
            "platform": settings.platform.name,
            "problems": [],
            "file_problems": (),
        }
        with self._telling:
            self._version += 1
            self._file_problems = []
            if plays:
                self._ordered = self._version
            self.board.tell(version=self._version, **facts, **({"making": True} if plays else {}))
        if plays:
            self._studio.order(self._version, film)

    def _show_media(self, number: int, media: Media) -> None:
        with self._telling:
            done = {"making": False} if number == self._ordered else {}
            self.board.tell(media=number if media.file else 0, note=media.note, **done)
