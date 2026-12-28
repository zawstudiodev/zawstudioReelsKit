"""Puts several covers on one sheet, as profiles show them, and checks each of them."""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from reelskit.delivery.cover_suggestions import parse_values
from reelskit.delivery.profiles import Ratio
from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.stills import GRID_CROP
from reelskit.project.canvas import Label, choose_font
from reelskit.project.margins import Element
from reelskit.standards import COVER_TILE_WIDTH, LAYOUT_SIZE, MIN_COVER_CONTRAST, MIN_TILE_TEXT_PX
from reelskit.work_folder import work_folder

COLUMN = 384
FULL = 360
TILE = (118, 157)
GREY = "0x9e9e9e"
LINE, MARGIN, TEXT_SIZE = 36, 12, 26
LOOKS = "looks.txt"


class Look(NamedTuple):
    """``contrast`` is the darkest part against the brightest, from 0 to 255.

    ``edge`` is the width of the edges in pixels.
    """

    contrast: float
    edge: float


class Text(NamedTuple):
    """One text of a cover in layout pixels. ``size`` is the height of its letters."""

    box: Element
    size: float


def cut_by_grid(texts: Sequence[Text], ratio: Ratio) -> list[str]:
    """Name the texts that leave the centered 3:4 part, which is all that a profile grid shows."""
    width = min(ratio.width, ratio.height * 3 / 4)
    height = min(ratio.height, ratio.width * 4 / 3)
    left, top = (ratio.width - width) / 2, (ratio.height - height) / 2
    found = []
    for text in texts:
        box = text.box
        out = box.x < left - 1 or box.x + box.width > left + width + 1
        if box.y is not None and box.height is not None:
            out = out or box.y < top - 1 or box.y + box.height > top + height + 1
        if out:
            found.append(box.name)
    return found


def tile_height(size: float, ratio: Ratio) -> float:
    """Return how high a text is in the small tile of a phone."""
    return size * COVER_TILE_WIDTH / min(ratio.width, ratio.height * 3 / 4, LAYOUT_SIZE[0])


def small_texts(texts: Sequence[Text], ratio: Ratio) -> list[tuple[str, float]]:
    heights = ((text.box.name, tile_height(text.size, ratio)) for text in texts)
    return [(name, height) for name, height in heights if height < MIN_TILE_TEXT_PX]


def measure(picture: Path) -> Look:
    """Measure the part of the cover that the grid shows."""
    filters = f"{GRID_CROP},scale=540:-2,format=yuv420p,signalstats,blurdetect,metadata=print:file={LOOKS}"
    with work_folder("reels-cover-") as folder:
        run_ffmpeg("-i", picture.absolute(), "-vf", filters, "-f", "null", "-", folder=folder)
        values = parse_values((folder / LOOKS).read_text(encoding="utf-8"))[0]
    contrast = values.get("YMAX", 0) - values.get("YMIN", 0)
    return Look(round(contrast, 1), round(values.get("blur", 0), 2))


def little_contrast(look: Look) -> bool:
    return look.contrast < MIN_COVER_CONTRAST


def _column(picture: Path, label: str, out: Path, folder: Path) -> None:
    """Stack the whole cover, the part in the grid and a small tile between grey ones."""
    width, height = TILE
    side = (COLUMN - 3 * width - 4) // 2
    middle = side + width + 2
    grey = ",".join(
        f"drawbox=x={x}:y={MARGIN}:w={width}:h={height}:color={GREY}:t=fill" for x in (side, middle + width + 2)
    )
    (folder / "label.txt").write_text(label, encoding="utf-8")
    drawn = Label(MARGIN, LINE - 8, label, TEXT_SIZE, "#202020").filter("label.txt")
    filters = (
        f"[0:v]split=3[a][b][c];"
        f"[a]scale={FULL}:-2,pad={COLUMN}:ih+{MARGIN}:{(COLUMN - FULL) // 2}:0:white,format=rgb24[full];"
        f"[b]{GRID_CROP},scale={FULL}:-2,pad={COLUMN}:ih+{MARGIN}:{(COLUMN - FULL) // 2}:{MARGIN}:white,"
        f"format=rgb24[grid];"
        f"[c]{GRID_CROP},scale={width}:{height},pad={COLUMN}:{height + 2 * MARGIN}:{middle}:{MARGIN}:white,"
        f"format=rgb24,{grey}[tile];"
        f"[full][grid][tile]vstack=3,pad=iw:ih+{LINE}:0:{LINE}:white,{drawn}"
    )
    result = ("-filter_complex", filters, "-frames:v", "1", "-update", "1", out)
    run_ffmpeg("-i", picture.absolute(), *result, folder=folder)


def save_sheet(pictures: Sequence[Path], times: Sequence[float], out: Path) -> Path:
    """Put one column for each cover side by side: the whole cover, the grid and the small tile."""
    out.parent.mkdir(parents=True, exist_ok=True)
    labels = [f"{number}: {second:g} s" for number, second in enumerate(times, start=1)]
    with work_folder("reels-cover-") as folder:
        shutil.copyfile(choose_font(labels), folder / "font")
        columns = [folder / f"column{index}.png" for index in range(len(pictures))]
        for picture, label, column in zip(pictures, labels, columns, strict=True):
            _column(picture, label, column, folder)
        inputs = [argument for column in columns for argument in ("-i", column)]
        stack = ("-filter_complex", f"hstack={len(columns)}") if len(columns) > 1 else ()
        run_ffmpeg(*inputs, *stack, "-frames:v", "1", "-update", "1", out.absolute(), folder=folder)
    return out
