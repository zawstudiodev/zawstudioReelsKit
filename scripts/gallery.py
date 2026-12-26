"""Check the films in site/gallery and build the static page that shows them."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

from reelskit.film.picture import picture_size
from reelskit.schema import SpecError, build, read_object

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "site/gallery"
PAGE = "index.html"
TEMPLATE = Path(__file__).with_name("gallery.html")
ENGINES = {"ffmpeg": "ffmpeg", "motion": "Motion", "hyperframes": "HyperFrames"}
MATERIALS = ("music", "fonts", "pictures")
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
NO_LICENSE = frozenset({"", "?", "-", "none", "unknown", "todo", "tbd", "n/a", "[to be completed]"})
MAX_TITLE_LENGTH = 80
MAX_ALT_LENGTH = 300
MAX_FILE_BYTES = {".jpg": 200_000, ".webp": 500_000}
MAX_PREVIEW_WIDTH = 720
SHAPE = (9, 16)


@dataclass(frozen=True, slots=True)
class License:
    name: str
    license: str
    link: str


@dataclass(frozen=True, slots=True)
class Licenses:
    music: tuple[License, ...]
    fonts: tuple[License, ...]
    pictures: tuple[License, ...]


@dataclass(frozen=True, slots=True)
class Film:
    title: str
    author: str
    consent: bool
    engine: str
    length_s: float
    source: str
    alt: str
    licenses: Licenses
    film: str | None = None


def _is_web_address(text: str) -> bool:
    try:
        address = urlsplit(text)
        return address.scheme == "https" and bool(address.hostname) and address.username is None
    except ValueError:
        return False


def _license_problems(licenses: Licenses) -> list[str]:
    problems = []
    for material in MATERIALS:
        for number, item in enumerate(getattr(licenses, material), 1):
            place = f"licenses.{material} item {number}"
            if not item.name.strip():
                problems.append(f"{place} has no name")
            if item.license.strip().lower() in NO_LICENSE:
                problems.append(f"{place} has no license")
            if not _is_web_address(item.link):
                problems.append(f"{place} needs a link that starts with https://")
    return problems


def _film_problems(film: Film) -> list[str]:
    problems = [f"{name} is empty" for name in ("title", "author", "alt") if not getattr(film, name).strip()]
    if len(film.title) > MAX_TITLE_LENGTH:
        problems.append(f"title is longer than {MAX_TITLE_LENGTH} characters")
    if len(film.alt) > MAX_ALT_LENGTH:
        problems.append(f"alt is longer than {MAX_ALT_LENGTH} characters")
    if not film.consent:
        problems.append("consent must be true: the author agreed that the film is shown here")
    if film.engine not in ENGINES:
        problems.append(f"engine must be one of: {', '.join(ENGINES)}")
    if film.length_s <= 0:
        problems.append("length_s must be more than 0")
    for name in ("source", "film"):
        if (address := getattr(film, name)) is not None and not _is_web_address(address):
            problems.append(f"{name} must be a link that starts with https://")
    return problems + _license_problems(film.licenses)


def _picture_problems(path: Path) -> list[str]:
    limit = MAX_FILE_BYTES[path.suffix]
    if not path.is_file():
        return [f"{path.name} is missing"]
    if (size := path.stat().st_size) > limit:
        return [f"{path.name} has {size / 1000:.0f} kB, the limit is {limit / 1000:.0f} kB"]
    start = b"\xff\xd8\xff" if path.suffix == ".jpg" else b"RIFF"
    pixels = picture_size(path) if path.read_bytes().startswith(start) else None
    if pixels is None:
        return [f"{path.name} is not a {path.suffix[1:].upper()} picture"]
    if pixels[0] > MAX_PREVIEW_WIDTH or pixels[0] * SHAPE[1] != pixels[1] * SHAPE[0]:
        return [f"{path.name} is {pixels[0]} x {pixels[1]} px, it needs the shape 9:16 and at most 720 px of width"]
    return []


def read_film(path: Path) -> Film:
    """Read one entry with its two pictures. Every problem is reported at once."""
    problems = [] if NAME.fullmatch(path.stem) else ["the name may have only a-z, 0-9 and single hyphens"]
    for suffix in MAX_FILE_BYTES:
        problems += _picture_problems(path.with_suffix(suffix))
    try:
        film = build(Film, read_object(path), path.name)
    except SpecError as error:
        raise SpecError(problems + [text.removeprefix(f"{path.name}: ") for text in error.problems]) from None
    if problems := problems + _film_problems(film):
        raise SpecError(problems)
    return film


def read_gallery(folder: Path) -> tuple[dict[str, Film], list[str]]:
    films: dict[str, Film] = {}
    problems: list[str] = []
    entries = sorted(folder.glob("*.json"))
    for path in entries:
        try:
            films[path.stem] = read_film(path)
        except SpecError as error:
            problems += [f"{path.name}: {problem}" for problem in error.problems]
    known = {path.with_suffix(suffix).name for path in entries for suffix in (".json", *MAX_FILE_BYTES)}
    others = sorted(path.name for path in folder.iterdir() if path.name not in known | {PAGE})
    return films, problems + [f"{name}: does not belong to an entry" for name in others]


def _license_line(material: str, items: tuple[License, ...]) -> str:
    links = [f'<a href="{escape(item.link)}">{escape(item.license)}</a>' for item in items]
    texts = [f"{escape(item.name)} ({link})" for item, link in zip(items, links, strict=True)]
    return f"        <li>{material.capitalize()}: {', '.join(texts) or 'none used'}</li>"


def film_card(name: str, film: Film) -> str:
    alt = escape(film.alt)
    links = [f'<a href="{escape(film.source)}">Source files</a>']
    if film.film is not None:
        links.append(f'<a href="{escape(film.film)}">Whole film</a>')
    lines = [
        f'    <article class="film" id="{name}">',
        f'      <img src="{name}.jpg" alt="{alt}" width="720" height="1280" loading="lazy">',
        f"      <h2>{escape(film.title)}</h2>",
        f"      <p>{escape(film.author)} · {ENGINES[film.engine]} · {film.length_s:g} s</p>",
        f"      <p>{' · '.join(links)}</p>",
        "      <details>",
        "        <summary>Moving preview</summary>",
        f'        <img src="{name}.webp" alt="Moving preview: {alt}" width="360" height="640" loading="lazy">',
        "      </details>",
        "      <h3>Licenses</h3>",
        "      <ul>",
        *(_license_line(material, getattr(film.licenses, material)) for material in MATERIALS),
        "      </ul>",
        "    </article>",
    ]
    return "\n".join(lines)


def gallery_page(films: dict[str, Film]) -> str:
    cards = "\n".join(film_card(name, film) for name, film in films.items())
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(films=cards)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the films in site/gallery and build their page.")
    parser.add_argument("action", choices=("check", "build"))
    parser.add_argument("--folder", type=Path, default=GALLERY)
    options = parser.parse_args(argv)
    films, problems = read_gallery(options.folder)
    if problems:
        print("\n".join(f"[!!] {problem}" for problem in problems), file=sys.stderr)
        return 1
    print(f"[OK] films in the gallery: {len(films)}")
    if options.action == "build":
        (options.folder / PAGE).write_text(gallery_page(films), encoding="utf-8", newline="\n")
        print(f"[OK] saved {options.folder / PAGE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
