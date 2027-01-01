"""Audio description: short spoken or written sentences about the picture, placed where nobody speaks."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.schema import build, read_object
from reelskit.standards import DESCRIPTION_MARGIN_S, DESCRIPTION_MIN_PAUSE_S, DESCRIPTION_WORDS_PER_S

FILE = Path("data") / "description.json"
VOICE_FOLDER = Path("data") / "description_voice"

type Span = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Description:
    """One sentence about the picture. ``file`` is its recording, from the folder of the project."""

    at: float
    text: str
    file: str | None = None

    def __post_init__(self) -> None:
        if self.at < 0 or not self.text.strip():
            raise ValueError("a description needs a time of 0 or more and a text")


@dataclass(frozen=True, slots=True)
class Script:
    descriptions: tuple[Description, ...]


def load(project: Path) -> tuple[Description, ...]:
    path = project / FILE
    if not path.is_file():
        raise FileNotFoundError(f"no {FILE.as_posix()} in {project}, run `reels describe {project} --propose` first")
    return tuple(sorted(build(Script, read_object(path), path.name).descriptions, key=lambda item: item.at))


def pauses(speech: Iterable[Span], duration: float) -> list[Span]:
    """Return the parts of a film that are long enough for a description and stay clear of all speech."""
    free: list[Span] = []
    start = 0.0
    for begin, end in [*sorted(speech), (duration, duration)]:
        stop = min(begin - DESCRIPTION_MARGIN_S if begin < duration else duration, duration)
        if stop - start >= DESCRIPTION_MIN_PAUSE_S:
            free.append((round(start, 3), round(stop, 3)))
        start = max(start, end + DESCRIPTION_MARGIN_S)
    return free


def words_that_fit(seconds: float) -> int:
    return int(seconds * DESCRIPTION_WORDS_PER_S)


def problem(item: Description, length: float | None, free: Sequence[Span]) -> str | None:
    """Return why a description does not fit its place. ``length`` is of its recording, or None without one."""
    place = next((span for span in free if span[0] <= item.at < span[1]), None)
    name = f"description at {item.at:g} s"
    if place is None:
        return f"{name} is not in a pause, so it would cover speech or has no room"
    room = place[1] - item.at
    if length is not None and length > room:
        return f"{name} lasts {length:.1f} s and its pause has {room:.1f} s, make it shorter"
    words = len(item.text.split())
    if length is None and words > words_that_fit(room):
        return f"{name} has {words} words and about {words_that_fit(room)} fit its pause of {room:.1f} s"
    return None


def as_text(items: Sequence[Description]) -> str:
    """Return the descriptions as text for the post."""
    return "".join(f"{int(item.at) // 60}:{int(item.at) % 60:02d} {item.text.strip()}\n" for item in items)
