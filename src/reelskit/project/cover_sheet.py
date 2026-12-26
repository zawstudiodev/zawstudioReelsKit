"""Shows covers side by side: the whole picture, the part that a 3:4 profile grid shows, and a small tile."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery import stills
from reelskit.delivery.runner import run_ffmpeg
from reelskit.project.canvas import Canvas, Label, choose_font
from reelskit.project.cover_check import Cover
from reelskit.standards import GRID_COLUMNS, PHONE_WIDTH

MARGIN, GAP, FRAME = 32, 40, 1
TITLE_SIZE, TEXT_SIZE = 30, 18
TILE_GAP = 3
INK, GRAY, LINE = "#1F2328", "#57606A", "#D0D7DE"
OTHER_TILES = ("#C9CED4", "#B4BBC3", "#DDE1E5")
ROWS = ("the whole cover", "the 3:4 part in a profile grid", "a small tile next to others")


@dataclass(frozen=True, slots=True)
class Place:
    """Where a cover is drawn. ``grid`` means only its 3:4 part."""

    x: int
    y: int
    width: int
    height: int
    grid: bool = False

    def filter(self) -> str:
        crop = f"{stills.GRID_CROP}," if self.grid else ""
        return f"{crop}scale={self.width}:{self.height}:flags=lanczos"


def _add_row(canvas: Canvas, title: str, height: int) -> int:
    """Write the name of a row and return the first line of its pictures."""
    top = canvas.add_space(TEXT_SIZE * 2 + height + GAP)
    canvas.labels.append(Label(MARGIN, top + TEXT_SIZE, title, TEXT_SIZE, GRAY))
    return top + TEXT_SIZE * 2


def _tiles(canvas: Canvas, x: int, y: int) -> Place:
    """Draw the gray tiles of a profile and return the free place in the middle."""
    width = (PHONE_WIDTH - (GRID_COLUMNS - 1) * TILE_GAP) // GRID_COLUMNS
    height = width * 4 // 3
    for index in range(GRID_COLUMNS**2):
        row, column = divmod(index, GRID_COLUMNS)
        color = OTHER_TILES[(row + 2 * column) % len(OTHER_TILES)]
        canvas.rectangle(x + column * (width + TILE_GAP), y + row * (height + TILE_GAP), width, height, color)
    return Place(x + width + TILE_GAP, y + height + TILE_GAP, width, height, grid=True)


def _draw(covers: Sequence[Cover]) -> tuple[Canvas, list[list[Place]]]:
    """Return the sheet without the covers, and the places of each of them."""
    canvas = Canvas(2 * MARGIN + len(covers) * (PHONE_WIDTH + GAP) - GAP)
    lefts = [MARGIN + index * (PHONE_WIDTH + GAP) for index in range(len(covers))]
    top = canvas.add_space(MARGIN + TITLE_SIZE + GAP // 2)
    for number, (left, cover) in enumerate(zip(lefts, covers, strict=True), start=1):
        canvas.labels.append(Label(left, top + MARGIN + TITLE_SIZE, f"{number}:  {cover.name}", TITLE_SIZE, INK))
    first = covers[0].frame
    whole, grid = PHONE_WIDTH * first.height // first.width, PHONE_WIDTH * 4 // 3
    tops = [_add_row(canvas, title, height) for title, height in zip(ROWS, (whole, grid, grid), strict=True)]
    places: list[list[Place]] = []
    for left in lefts:
        large = [Place(left, tops[0], PHONE_WIDTH, whole), Place(left, tops[1], PHONE_WIDTH, grid, grid=True)]
        for place in large:
            size = place.width + 2 * FRAME, place.height + 2 * FRAME
            canvas.rectangle(place.x - FRAME, place.y - FRAME, *size, LINE)
        places.append([*large, _tiles(canvas, left, tops[2])])
    return canvas, places


def _graph(places: Sequence[Sequence[Place]]) -> Iterator[str]:
    """Put the pictures on the sheet, which is the first input."""
    last = "0"
    for number, own in enumerate(places, start=1):
        names = [f"p{number}{index}" for index in range(len(own))]
        yield f"[{number}]split={len(own)}{''.join(f'[{name}]' for name in names)}"
        for name, place in zip(names, own, strict=True):
            yield f"[{name}]{place.filter()}[s{name}]"
            yield f"[{last}][s{name}]overlay={place.x}:{place.y}:format=gbrp[o{name}]"
            last = f"o{name}"
    yield f"[{last}]null"


def save_sheet(covers: Sequence[Cover], out: Path) -> Path:
    canvas, places = _draw(covers)
    with tempfile.TemporaryDirectory(prefix="reels-covers-") as temporary:
        empty = canvas.save(Path(temporary) / "empty.png", choose_font(label.text for label in canvas.labels))
        inputs = [part for file in (empty, *(cover.frame.picture for cover in covers)) for part in ("-i", file)]
        sheet = Path(temporary) / "sheet.png"
        run_ffmpeg(*inputs, "-filter_complex", ";".join(_graph(places)), "-frames:v", "1", "-pix_fmt", "rgb24", sheet)
        return stills.export(sheet, out)
