"""What the preview needs from each kind of film: its facts, and the sound or the draft that the page plays."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import ClassVar

from reelskit.delivery.freshness import changed_input
from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.delivery.settings import ENGINE_FILES, Choice, Settings, engine_file, resolve
from reelskit.delivery.timing import Span
from reelskit.film import spec as film
from reelskit.film.providers import require_provider
from reelskit.film.soundtrack import has_sound
from reelskit.film.validation import validate_film
from reelskit.motion import spec as motion
from reelskit.motion.access import Access, film_access
from reelskit.motion.camera import page_scripts
from reelskit.motion.render import compose_score, packages_fix
from reelskit.project.timeline import PICTURE_TYPES, finished_film
from reelskit.schema import SpecError

DRAFT_SIZE = SIZES["720p"]
DRAFT = QUALITIES["draft"]


@dataclass(frozen=True, slots=True)
class Media:
    """The file that the page plays, when there is one, and what the user should know about it."""

    file: Path | None = None
    note: str = ""


def _finished(project: Path, root: Path, name: str) -> Media:
    """Take the media from the last render, and say when the project has changed since then."""
    result = finished_film(project)
    age = ", which is older than the project" if changed_input(project, result, root) else ""
    return Media(result, f"{name} comes from {result.name}{age}")


@dataclass(frozen=True, slots=True)
class PageFilm:
    """An animated film. The browser of the user draws its page, so only its sound has to be made."""

    kind: ClassVar[str] = "page"
    project: Path
    root: Path
    spec: motion.MotionSpec
    access: Access
    scripts: tuple[str, ...]

    @property
    def fps(self) -> int:
        return self.spec.fps

    @property
    def frames(self) -> int:
        return self.spec.frames

    @property
    def size(self) -> tuple[int, int]:
        return self.spec.width, self.spec.height

    def shows(self, file: Path) -> bool:
        """Tell whether a file that the browser asked for is the page of the film."""
        return file == self.access.locate(Path(self.spec.page).as_posix())

    def plays(self, changed: set[Path]) -> bool:
        return any(path.suffix.lower() not in PICTURE_TYPES for path in changed)

    def make_media(self, target: Path) -> Media:
        try:
            return Media(compose_score(self.spec, self.root, target.with_suffix(".wav")))
        except ModuleNotFoundError as error:
            if finished_film(self.project).is_file() and has_sound(finished_film(self.project)):
                return _finished(self.project, self.root, "the sound")
            return Media(note=f"no sound, because the package {error.name} is missing. Run: {packages_fix()}")


@dataclass(frozen=True, slots=True)
class TextFilm:
    """A film from ``film.json``. ffmpeg draws it, so the page gets single frames until the draft is ready."""

    kind: ClassVar[str] = "video"
    root: Path
    spec: film.FilmSpec

    @property
    def fps(self) -> int:
        return self.spec.fps

    @property
    def frames(self) -> int:
        return max(1, round(self.spec.duration_s * self.fps))

    @property
    def size(self) -> tuple[int, int]:
        return self.spec.size

    def plays(self, changed: set[Path]) -> bool:
        return True

    def make_media(self, target: Path) -> Media:
        file = target.with_suffix(".mp4")
        require_provider(self.spec.provider).render(self.spec, self.root, file, DRAFT_SIZE, DRAFT)
        return Media(file)

    def save_frame(self, number: int, target: Path) -> None:
        frame = Span(number, number + 1, self.fps)
        require_provider(self.spec.provider).still(self.spec, self.root, frame, target, DRAFT_SIZE)


type Film = PageFilm | TextFilm


def _refuse(problems: list[str]) -> None:
    if problems:
        raise SpecError(problems)


def sets_fps(project: Path, file: Path) -> bool:
    """Tell whether a change of this file can alter the frame rate of the film."""
    return file.parent == project / "video" or file.name in {"reel.json", *ENGINE_FILES}


def open_film(project: Path, root: Path, fps: int | None = None) -> tuple[Film, Settings]:
    """Read a film with the settings of a render. Every problem that would stop the render is raised at once.

    ``fps`` is the frame rate from the last reading. Without it the footage may have to be measured, which takes long.
    """
    path = engine_file(project)
    if path is None:
        raise FileNotFoundError(f"no motion.json or film.json in {project / 'data'}")
    settings = resolve(project, Choice(fps, quality=DRAFT.name))
    if path.name == "motion.json":
        page = replace(motion.load_spec(path), fps=settings.fps)
        _refuse(motion.problems(page, root))
        access = film_access(root, page.page, page.allow_folders)
        return PageFilm(project, root, page, access, tuple(page_scripts(root))), settings
    text = replace(film.load_spec(path), fps=settings.fps)
    _refuse(validate_film(text, root))
    return TextFilm(root, text), settings
