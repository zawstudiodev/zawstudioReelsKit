"""Draw docs/assets/depth-bands.png: one dark gradient saved by the kit with 8 bits and with 10 bits.

The left half is the 8-bit HEVC file and the right half the 10-bit one. Both are read as the stored brightness and made
brighter in the same way, so that the bands can be seen.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from array import array
from dataclasses import replace
from pathlib import Path

from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.profiles import QUALITIES, SIZES

PICTURE = Path(__file__).resolve().parents[1] / "docs/assets/depth-bands.png"
WIDTH, HEIGHT = 360, 960
DARKEST, LIGHTEST = 0, 32
GAP = 8
GAIN = 6
BLACK = 16


def brightness(depth: int, folder: Path) -> list[float]:
    """Save the gradient with this depth and return the stored brightness of every row, in steps of 8 bits."""
    rows = (round(DARKEST + (LIGHTEST - DARKEST) * row / (HEIGHT - 1)) for row in range(HEIGHT))
    gradient = b"".join(bytes([level]) * (WIDTH * 3) for level in rows)
    film = folder / f"{depth}.mp4"
    quality = replace(QUALITIES["standard"], codec="hevc", depth=depth)
    source = ("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", "30", "-i", "-")
    encoder = video_arguments(30, SIZES["720p"], quality)
    command = ["ffmpeg", "-v", "error", *source, "-vf", video_filter(WIDTH, HEIGHT, depth=depth), *encoder, str(film)]
    subprocess.run(command, input=gradient * 30, check=True)
    pixels = "gray10le" if depth == 10 else "gray"
    read = ["ffmpeg", "-v", "error", "-i", str(film), "-vf", "extractplanes=y", "-frames:v", "1"]
    made = subprocess.run([*read, "-pix_fmt", pixels, "-f", "rawvideo", "-"], capture_output=True, check=True)
    if depth == 8:
        return [float(value) for value in made.stdout[WIDTH // 2 :: WIDTH]]
    values = array("H", made.stdout)
    if sys.byteorder == "big":
        values.byteswap()
    return [value / 4 for value in values[WIDTH // 2 :: WIDTH]]


def draw(picture: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        columns = [brightness(depth, Path(folder)) for depth in (8, 10)]
    halves = ([bytes([min(255, max(0, round((value - BLACK) * GAIN)))]) * WIDTH for value in part] for part in columns)
    rows = b"".join((bytes([255]) * GAP).join(pair) for pair in zip(*halves, strict=True))
    size = f"{2 * WIDTH + GAP}x{HEIGHT}"
    source = ("-f", "rawvideo", "-pix_fmt", "gray", "-s", size, "-i", "-")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *source, "-frames:v", "1", str(picture)], input=rows, check=True)


if __name__ == "__main__":
    draw(PICTURE)
