"""One part of each kind that a plugin can add to the kit: an engine, a check and a command."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from reelskit.cli import console
from reelskit.film.providers import FfmpegProvider
from reelskit.film.spec import FilmSpec, Scene, load_spec

REELSKIT_INTERFACE = 1
PLACEHOLDERS = ("lorem ipsum", "your text")


def _marked(spec: FilmSpec) -> FilmSpec:
    mark = Scene(start=0, end=spec.duration_s, text="DRAFT", size=60, y=300, color="#FF3B30")
    return replace(spec, scenes=(*spec.scenes, mark))


class DraftMark(FfmpegProvider):
    """Draws a text film with the ffmpeg engine of the kit and writes DRAFT at the top of every picture."""

    name = "draft-mark"

    def render(self, spec: FilmSpec, *args: Any, **options: Any) -> Path:
        return super().render(_marked(spec), *args, **options)

    def still(self, spec: FilmSpec, *args: Any, **options: Any) -> Path:
        return super().still(_marked(spec), *args, **options)

    def stills(self, spec: FilmSpec, *args: Any, **options: Any) -> list[Path]:
        return super().stills(_marked(spec), *args, **options)


draft_mark = DraftMark()


def placeholder_text(project: Path) -> list[str]:
    """Find texts that were meant to be replaced before the film is published."""
    path = project / "data" / "film.json"
    scenes = load_spec(path).scenes if path.is_file() else ()
    texts = [block.text for scene in scenes for block in scene.blocks]
    found = [text for text in texts if any(words in text.lower() for words in PLACEHOLDERS)]
    return [f"{path.name} still shows '{text}'" for text in found]


def script(parser: argparse.ArgumentParser) -> Callable[[argparse.Namespace], int]:
    """Describe the arguments of ``reels script`` and return the function that runs it."""
    parser.description = "Print the texts of a text film with their times, for example for a voice-over."
    parser.add_argument("project_dir", type=Path)
    return _print_script


def _print_script(args: argparse.Namespace) -> int:
    scenes = load_spec(args.project_dir / "data" / "film.json").scenes
    rows = [(f"{scene.start:g} s", block.text.replace("\n", " ")) for scene in scenes for block in scene.blocks]
    console.show(console.table(("Start", "Text"), rows), script=rows)
    return 0
