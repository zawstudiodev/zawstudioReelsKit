"""Finds where the picture of two films differs and shows the moments side by side."""

from __future__ import annotations

import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from reelskit.delivery import metadata
from reelskit.delivery.runner import run_ffmpeg
from reelskit.project.canvas import Label, choose_font
from reelskit.project.captions import clock
from reelskit.standards import (
    MAX_COMPARED_MOMENTS,
    MAX_SAME_BLOCK,
    MIN_SAME_SSIM,
    SAME_LENGTH_S,
    SAME_LOUDNESS_LU,
)
from reelskit.work_folder import work_folder

PICTURE_WIDTH = 360
BLOCK = 8
JOIN_S = 1.0
LINE, MARGIN, TEXT_SIZE = 36, 10, 26
_SSIM = re.compile(r"^n:\d+ .*All:([\d.]+)", re.MULTILINE)
_BLOCK = re.compile(r"^lavfi\.signalstats\.YMAX=(\d+)", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Film:
    """What two films are compared by. ``loudness`` is None without a measurable sound."""

    duration: float
    width: int
    height: int
    fps: float
    video: str
    sound: str
    size_mb: float
    loudness: float | None = None


class Span(NamedTuple):
    """A part where the picture differs. ``frame`` is the one with the biggest difference."""

    start: float
    end: float
    frame: int
    ssim: float
    block: int


def read_film(file: Path, loudness: float | None = None) -> Film:
    data = metadata.read(file)
    streams = data.get("streams", ())
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"{file.name} has no picture to compare")
    sound: dict[str, Any] = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
    top, bottom = map(int, video["avg_frame_rate"].split("/"))
    if not top or not bottom:
        top, bottom = map(int, video["r_frame_rate"].split("/"))
    return Film(
        float(data["format"]["duration"]),
        video["width"],
        video["height"],
        round(top / bottom, 3),
        video["codec_name"],
        sound.get("codec_name", ""),
        round(file.stat().st_size / 1e6, 1),
        loudness,
    )


def fact_differences(first: Film, second: Film) -> list[str]:
    """Name what differs besides the picture. The size of the file alone is not a difference."""
    found = []
    if abs(first.duration - second.duration) > SAME_LENGTH_S:
        found.append(f"length {first.duration:.2f} s and {second.duration:.2f} s")
    if (first.width, first.height) != (second.width, second.height):
        found.append(f"picture size {first.width}x{first.height} and {second.width}x{second.height}")
    if abs(first.fps - second.fps) > 0.01:
        found.append(f"frame rate {first.fps:g} and {second.fps:g} fps")
    if (first.video, first.sound) != (second.video, second.sound):
        found.append(
            f"format {first.video}/{first.sound or 'no sound'} and {second.video}/{second.sound or 'no sound'}"
        )
    if first.loudness is not None and second.loudness is not None:
        if abs(first.loudness - second.loudness) > SAME_LOUDNESS_LU:
            found.append(f"loudness {first.loudness:.1f} and {second.loudness:.1f} LUFS")
    elif (first.loudness is None) != (second.loudness is None):
        found.append("only one film has a sound that can be measured")
    return found


def _aligned(film: Film) -> str:
    """Bring both films to the frames and the size of the first one."""
    return f"setpts=PTS-STARTPTS,fps={film.fps:g},scale={film.width}:{film.height},format=yuv420p"


def spans(ssim: Sequence[float], blocks: Sequence[int], fps: float) -> list[Span]:
    """Join the differing frames that are close to each other into parts."""
    found: list[Span] = []
    for frame, (similar, block) in enumerate(zip(ssim, blocks, strict=False)):
        if similar >= MIN_SAME_SSIM and block <= MAX_SAME_BLOCK:
            continue
        start, end = frame / fps, (frame + 1) / fps
        worst = Span(start, end, frame, similar, block)
        if found and start - found[-1].end <= JOIN_S:
            last = found.pop()
            worst = max(last, worst, key=lambda span: (span.block, -span.ssim))
            worst = worst._replace(start=last.start, end=end)
        found.append(worst)
    return found


def picture_differences(first: Path, second: Path, film: Film) -> list[Span]:
    """Compare every frame by SSIM and by the largest difference of a small block, which catches a moved text."""
    pictures = _aligned(film)
    ends = "shortest=1:repeatlast=0"
    filters = (
        f"[0:v]{pictures},split[a1][a2];[1:v]{pictures},split[b1][b2];"
        f"[a1][b1]ssim=stats_file=ssim.txt:{ends}[s];"
        f"[a2][b2]blend=all_mode=difference:{ends},scale=iw/{BLOCK}:ih/{BLOCK}:flags=area,signalstats,"
        "metadata=print:key=lavfi.signalstats.YMAX:file=blocks.txt[d]"
    )
    with work_folder("reels-compare-") as folder:
        inputs = ("-i", first.absolute(), "-i", second.absolute(), "-filter_complex", filters)
        run_ffmpeg(*inputs, "-map", "[s]", "-f", "null", "-", "-map", "[d]", "-f", "null", "-", folder=folder)
        ssim = [float(value) for value in _SSIM.findall((folder / "ssim.txt").read_text(encoding="utf-8"))]
        blocks = [int(value) for value in _BLOCK.findall((folder / "blocks.txt").read_text(encoding="utf-8"))]
    return spans(ssim, blocks, film.fps)


def biggest(found: Sequence[Span]) -> list[Span]:
    """Return the parts with the biggest differences, in the order of the film."""
    return sorted(sorted(found, key=lambda span: (-span.block, span.ssim))[:MAX_COMPARED_MOMENTS])


def save_sheet(first: Path, second: Path, film: Film, found: Sequence[Span], out: Path) -> Path:
    """Put one row for each part: the first film, the second one and their difference, made brighter."""
    out.parent.mkdir(parents=True, exist_ok=True)
    shown = biggest(found)
    labels = [f"{clock(span.frame / film.fps)}   first | second | difference" for span in shown]
    with work_folder("reels-compare-") as folder:
        shutil.copyfile(choose_font(labels), folder / "font")
        rows = []
        for index, (span, label) in enumerate(zip(shown, labels, strict=True)):
            pick = rf"{_aligned(film)},select=eq(n\,{span.frame}),scale={PICTURE_WIDTH}:-2"
            (folder / f"{index}.txt").write_text(label, encoding="utf-8")
            drawn = Label(MARGIN, LINE - 8, label, TEXT_SIZE, "#202020").filter(f"{index}.txt")
            filters = (
                f"[0:v]{pick},split[a1][a2];[1:v]{pick},split[b1][b2];"
                "[a2][b2]blend=all_mode=difference,format=gray,lutyuv=y=val*4[d];"
                f"[a1][b1][d]hstack=3,pad=iw:ih+{LINE}:0:{LINE}:white,{drawn}"
            )
            rows.append(folder / f"row{index}.png")
            inputs = ("-i", first.absolute(), "-i", second.absolute(), "-filter_complex", filters)
            run_ffmpeg(*inputs, "-frames:v", "1", "-update", "1", rows[-1], folder=folder)
        sources = [argument for row in rows for argument in ("-i", row)]
        stack = ("-filter_complex", f"vstack={len(rows)}") if len(rows) > 1 else ()
        run_ffmpeg(*sources, *stack, "-frames:v", "1", "-update", "1", out.absolute(), folder=folder)
    return out
