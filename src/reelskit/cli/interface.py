"""``reels frames --interface``: the film as it looks in a feed, under a neutral interface of a video app."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
from pathlib import Path

from reelskit.cli import console
from reelskit.delivery import interface
from reelskit.delivery.post_text import post_file
from reelskit.delivery.profiles import VERTICAL, Ratio
from reelskit.project.config import film_length
from reelskit.project.results import claim_results, finished_film
from reelskit.shell import quoted
from reelskit.work_folder import work_folder

MOMENTS = 4

type FrameSaver = Callable[[Path], Mapping[float, Path]]


def _post_text(project: Path, platform: str) -> str:
    file = post_file(project, platform)
    text = "" if file is None else file.read_text(encoding="utf-8-sig").strip()
    if not text:
        console.warning(f"no publish.{platform}.md or publish.md, so the description in the picture is a sample text")
    return text or interface.SAMPLE_TEXT


def require_options(args: argparse.Namespace, ratio: Ratio) -> None:
    if args.zones or args.every:
        raise ValueError("--interface draws the whole interface, remove --zones and --every")
    if ratio != VERTICAL:
        raise ValueError(f"--interface shows a film that fills the phone, so it needs 9:16, not {ratio.name}")


def save(args: argparse.Namespace, frames: FrameSaver) -> int:
    """Save the picture, and with ``--video`` also a short film. ``frames`` draws the chosen moments into a folder."""
    project: Path = args.project_dir
    platform: str = args.interface
    out: Path = args.out or claim_results(project) / f"interface-{platform}.png"
    if out.suffix.lower() != ".png":
        raise ValueError(f"--out must be a PNG file, not '{out.name}'")
    film = finished_film(project)
    if args.video and not film.is_file():
        raise FileNotFoundError(f"--video needs the finished film, run `reels render {quoted(project)}` first")
    length = film_length(project)
    if length is None:
        raise ValueError("the length of the film is not known, set it in the data of the project")
    text = _post_text(project, platform)
    with work_folder("reels-interface-") as folder:
        overlay = folder / "interface.png"
        if interface.save_overlay(platform, text, overlay):
            console.warning(
                "the font of the picture cannot draw some characters of the description, such as emoji, "
                "so each of them is shown as a dot"
            )
        moments = [(file, second / length) for second, file in frames(folder).items()]
        interface.save_picture(platform, overlay, moments, out.absolute())
        console.success(f"saved {len(moments)} moments under a neutral {platform} interface: {out}")
        video = out.with_suffix(".mp4")
        if args.video:
            interface.save_film(platform, overlay, film, length, video.absolute())
            console.success(f"saved the first {min(length, interface.FILM_SECONDS):g} s with the interface: {video}")
    console.provide(picture=str(out), video=str(video) if args.video else None)
    return 0
