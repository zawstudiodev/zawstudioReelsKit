"""Keeps finished parts of animated films, so a stopped render continues and an unchanged film is not drawn again."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import threading
from collections.abc import Iterator, Mapping
from dataclasses import asdict
from importlib import metadata
from pathlib import Path

from reelskit import __version__
from reelskit.motion.access import RUNTIME, film_access, project_folder
from reelskit.motion.spec import MotionSpec
from reelskit.project import workspace
from reelskit.standards import RENDER_CACHE_LIMIT_BYTES

FOLDER = workspace.WORK / ".cache" / "render"
RESULTS = "out"


def _files(folder: Path, skipped: Path | None = None) -> Iterator[Path]:
    for path, names, files in os.walk(folder):
        here = Path(path)
        names[:] = sorted(
            name for name in names if not name.startswith(".") and name != "__pycache__" and here / name != skipped
        )
        yield from (here / name for name in sorted(files) if not name.startswith("."))


def _digest(file: Path) -> str:
    with file.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def project_state(spec: MotionSpec, root: Path) -> str:
    """Name everything that the picture is made of: the settings, every file that the page can read and the kit.

    Results in ``out`` of the project are not a part of it, because every render adds to them.
    """
    root = root.resolve()
    own = project_folder(root, spec.page)
    results = None if own is None else (root / own / RESULTS).resolve()
    folders = list(film_access(root, spec.page, spec.allow_folders).folders)
    if own is None:
        folders.append((root / spec.page).parent.resolve())
    state = hashlib.sha256()
    settings = {"spec": asdict(spec), "kit": __version__, "playwright": _playwright_version()}
    state.update(json.dumps(settings, sort_keys=True, default=str).encode())
    for folder in folders:
        for file in _files(folder, results):
            name = file.relative_to(folder if folder == RUNTIME.resolve() else root).as_posix()
            state.update(f"{name}\0{_digest(file)}\0".encode())
    for file in sorted(Path(__file__).parent.glob("*.py")):
        state.update(file.read_bytes().replace(b"\r\n", b"\n"))
    return state.hexdigest()


def _playwright_version() -> str:
    """Each version of Playwright brings its own build of the browser."""
    try:
        return metadata.version("playwright")
    except metadata.PackageNotFoundError:
        return ""


def _encoder_version() -> str:
    """Tell one installed ffmpeg from another without starting it."""
    try:
        found = os.stat(shutil.which("ffmpeg") or "")
    except OSError:
        return ""
    return f"{found.st_size} {found.st_mtime_ns}"


class RenderCache:
    """Segments of finished frames by their key. A cache that cannot be read or written only costs time."""

    def __init__(self, folder: Path, state: str, limit: int = RENDER_CACHE_LIMIT_BYTES) -> None:
        self.folder, self.limit = folder, limit
        self._state = f"{state} {_encoder_version()}"

    def include(self, given: Mapping[str, object]) -> None:
        """Keep films apart by what else their pictures are made of: the size and the sound that the page can read."""
        if given:
            self._state += f" {hashlib.sha256(json.dumps(given, sort_keys=True).encode()).hexdigest()}"

    def path(self, frames: range) -> Path:
        key = hashlib.sha256(f"{self._state} {frames.start} {frames.stop}".encode()).hexdigest()
        return self.folder / f"{key}.mp4"

    def fetch(self, frames: range, target: Path) -> bool:
        """Copy a finished segment to ``target``, so another render cannot remove it in the middle of this one."""
        source = self.path(frames)
        try:
            if not source.stat().st_size:
                return False
            shutil.copyfile(source, target)
            os.utime(source)
        except OSError:
            return False
        return True

    def keep(self, frames: range, segment: Path) -> None:
        """Save a segment in one step, so a stopped command never leaves half of a file under its key."""
        target = self.path(frames)
        partial = target.with_name(f"{target.stem}.{os.getpid()}-{threading.get_ident()}.tmp")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with segment.open("rb") as source, partial.open("wb") as copy:
                shutil.copyfileobj(source, copy)
                copy.flush()
                os.fsync(copy.fileno())
            os.replace(partial, target)
        except OSError:
            # The cache is optional: a part that cannot be stored is drawn again next time.
            pass
        finally:
            with contextlib.suppress(OSError):
                partial.unlink(missing_ok=True)

    def trim(self) -> None:
        """Remove the segments that were used the longest ago until the folder is under its limit."""
        with contextlib.suppress(OSError):
            files = sorted(self.folder.glob("*.mp4"), key=lambda file: file.stat().st_mtime, reverse=True)
            total = 0
            for file in files:
                total += file.stat().st_size
                if total > self.limit:
                    file.unlink(missing_ok=True)


def open_cache(spec: MotionSpec, root: Path, limit: int | None = None) -> RenderCache | None:
    """Return the cache of this film, or None when a safe key cannot be made.

    A page with ``allow_network`` can show something new at any time, so it is always drawn again.
    """
    if spec.allow_network or not (root / workspace.WORK).is_dir():
        return None
    try:
        state = project_state(spec, root)
    except (OSError, ValueError):
        return None
    return RenderCache(root / FOLDER, state, RENDER_CACHE_LIMIT_BYTES if limit is None else limit)
