"""Finds sharp and bright moments of a film for its cover and tiles them into one sheet with their times."""

from __future__ import annotations

import math
import re
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.sheet import sheet_filter
from reelskit.project.canvas import Label, choose_font
from reelskit.work_folder import work_folder

CANDIDATES = 24
SUGGESTIONS = 6
COLUMNS = 3
PICTURE_WIDTH = 360
MEASURED_WIDTH = 540
TEXT_SIZE, LINE, MARGIN = 28, 36, 10
INK = "#202020"
LOOKS = "looks.txt"
_VALUE = re.compile(r"^lavfi\.(?:signalstats\.)?(YAVG|YMIN|YMAX|blur)=(\S+)$", re.MULTILINE)


class Look(NamedTuple):
    """``light`` is the mean brightness from 0 to 255. ``edge`` is the width of the edges, infinite without any."""

    light: float
    edge: float


def candidate_times(duration: float) -> list[float]:
    """Spread the moments evenly over the film."""
    return [round(duration * (index + 0.5) / CANDIDATES, 2) for index in range(CANDIDATES)]


def time_of_frame(frame: int, fps: int) -> float:
    """Return a short time that ``--at`` turns back into this frame, so it is never rounded down."""
    return math.ceil(round(frame / fps * 1000, 6)) / 1000


def parse_values(printed: str) -> list[dict[str, float]]:
    """Read what ffmpeg prints for every picture. A picture without edges has no width of edges or ``nan``."""
    pictures = re.split(r"^frame:", printed, flags=re.MULTILINE)[1:]
    return [{name: float(value) for name, value in _VALUE.findall(text) if "nan" not in value} for text in pictures]


def parse_looks(printed: str) -> list[Look]:
    return [Look(values.get("YAVG", 0), values.get("blur") or math.inf) for values in parse_values(printed)]


def best(looks: Sequence[Look]) -> list[int]:
    """Choose the brightest among the sharpest pictures, best first. Neighbours look alike, so only one of them."""
    order = sorted(range(len(looks)), key=lambda index: (-looks[index].light / looks[index].edge, -looks[index].light))
    chosen: list[int] = []
    for index in order:
        if len(chosen) < SUGGESTIONS and all(abs(index - other) > 1 for other in chosen):
            chosen.append(index)
    return chosen


def _source(codec: str) -> tuple[str, ...]:
    return "-f", "image2pipe", "-c:v", codec, "-i", "-"


def measure(pictures: Sequence[bytes], codec: str) -> list[Look]:
    filters = f"scale={MEASURED_WIDTH}:-2,format=yuv420p,signalstats,blurdetect,metadata=print:file={LOOKS}"
    with work_folder("reels-cover-") as folder:
        run_ffmpeg(*_source(codec), "-vf", filters, "-f", "null", "-", data=b"".join(pictures), folder=folder)
        return parse_looks((folder / LOOKS).read_text(encoding="utf-8"))


def _picture_height(picture: bytes, codec: str) -> int:
    """Return the height of a picture after the sheet makes it as narrow as its tiles."""
    scale = ("-vf", f"scale={PICTURE_WIDTH}:-2", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-")
    return len(run_ffmpeg(*_source(codec), *scale, data=picture)) // PICTURE_WIDTH


def save_sheet(pictures: Sequence[bytes], codec: str, times: Sequence[float], out: Path) -> Path:
    """Tile the pictures with the time under each."""
    out.parent.mkdir(parents=True, exist_ok=True)
    texts = [f"{second:g} s" for second in times]
    with work_folder("reels-cover-") as folder:
        shutil.copyfile(choose_font(texts), folder / "font")
        height = _picture_height(pictures[0], codec)
        strip = [f"pad=iw:ih+{2 * MARGIN + LINE}:0:0:white"]
        for index, text in enumerate(texts):
            (folder / f"{index}.txt").write_text(text, encoding="utf-8")
            label = Label(MARGIN, height + LINE, text, TEXT_SIZE, INK)
            strip.append(f"{label.filter(f'{index}.txt')}:enable='eq(n,{index})'")
        tiles = sheet_filter(len(pictures), columns=min(COLUMNS, len(pictures)), strip=",".join(strip))
        result = ("-vf", tiles, "-frames:v", "1", "-update", "1", str(out.absolute()))
        run_ffmpeg(*_source(codec), *result, data=b"".join(pictures), folder=folder)
    return out
