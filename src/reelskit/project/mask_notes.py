"""Names what the list of masked words cannot do, so that nobody trusts a film that still shows or plays a word."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from reelskit.delivery.settings import engine_file
from reelskit.film import spec as film
from reelskit.motion import spec as motion
from reelskit.project import hidden_words
from reelskit.project.mask import FILE_NAME, Masked, WordMask, load

SHOWN_NUMBERS = 10
PAGE_TYPES = frozenset({".html", ".htm", ".js", ".mjs"})
OTHER_FOLDERS = frozenset({"node_modules", "out"})


def _read_film(project: Path) -> film.FilmSpec | motion.MotionSpec | None:
    path = engine_file(project)
    if path is None:
        return None
    return motion.load_spec(path) if path.name == "motion.json" else film.load_spec(path)


def mask_of(project: Path) -> WordMask | None:
    """Return the list of a project, also when it has no film yet. Without a list nobody reads the film."""
    path = project / "data" / FILE_NAME
    spec = _read_film(project) if path.is_file() else None
    return load(path) if spec is None else spec.mask


def _pages(project: Path) -> Iterator[Path]:
    """List the pages and scripts of a project without packages, results and hidden folders."""
    for path in sorted(project.rglob("*")):
        parts = path.relative_to(project).parts
        other = any(part.startswith(".") or part in OTHER_FOLDERS for part in parts)
        if path.suffix.lower() in PAGE_TYPES and not other and path.is_file():
            yield path


def _other_texts(project: Path) -> Iterator[tuple[str, str]]:
    """Yield the texts that the film shows next to its captions, with their places."""
    spec = _read_film(project)
    if isinstance(spec, film.FilmSpec):
        yield from ((f"film.json: {name}", block.text) for name, block in spec.blocks.items())
    elif spec is not None:
        for file in _pages(project):
            yield file.relative_to(project).as_posix(), file.read_text(encoding="utf-8", errors="replace")


def _listed(names: Sequence[str]) -> str:
    more = f" and {len(names) - SHOWN_NUMBERS} more" if len(names) > SHOWN_NUMBERS else ""
    return f"{', '.join(names[:SHOWN_NUMBERS])}{more}"


def _quoted(words: Sequence[str]) -> str:
    return _listed([f"'{word}'" for word in words])


def notes(project: Path) -> list[str]:
    """Return a warning for every word that has no exact time, stands in no caption or in a text that stays."""
    mask = mask_of(project)
    if mask is None:
        return []
    return [*_caption_notes(mask, mask.read()), *_text_notes(mask, project)]


def _caption_notes(mask: WordMask, masked: Masked) -> Iterator[str]:
    if not masked.captions:
        advice = "make them with `reels captions`, because their words and times say what to hide"
        yield f"{FILE_NAME} hides nothing: the film has no captions in {mask.captions.name}, {advice}"
        return
    if masked.unused:
        yield (
            f"{FILE_NAME}: no caption holds {_quoted(masked.unused)}, so nothing was hidden for it. "
            f"Write a word as it stands in {mask.captions.name}, or with a * for any ending"
        )
    if unsure := list(dict.fromkeys(str(moment.caption) for moment in masked.moments if not moment.exact)):
        yield (
            f"{mask.captions.name}: masked words without an exact time, so the sound of their whole captions is "
            f"taken out. `reels captions` with --from-audio finds the time of every word. Captions: {_listed(unsure)}"
        )


def _text_notes(mask: WordMask, project: Path) -> Iterator[str]:
    for place, text in _other_texts(project):
        unused = hidden_words.find(mask.rules.words, [text]).unused
        if found := [word for word in mask.rules.words if word not in unused]:
            yield f"{place} holds {_quoted(found)}. Only captions and the sound are masked, so change this text"
