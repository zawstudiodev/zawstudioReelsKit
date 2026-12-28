from __future__ import annotations

import argparse
import math
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from reelskit.cli import checks, console, params, ratio
from reelskit.cli.arguments import Commands
from reelskit.delivery import contrast
from reelskit.delivery.settings import Choice, Settings, resolve
from reelskit.film import animation, ffmpeg
from reelskit.film import spec as film
from reelskit.film.captions import caption_blocks
from reelskit.film.layout import line_widths
from reelskit.film.scene import Scene
from reelskit.film.validation import load_fonts
from reelskit.motion import spec as motion
from reelskit.motion.camera import Camera
from reelskit.motion.render import survey
from reelskit.motion.safe_area import TextBox, moment_at
from reelskit.project.params import Given
from reelskit.standards import CONTRAST_STEP_S, MAX_CONTRAST_MOMENTS
from reelskit.work_folder import work_folder

QUOTE = 40
FULL_OPACITY = 0.95
_HIDE = """() => {
  const style = document.head.appendChild(document.createElement('style'));
  style.id = 'reelskit-no-letters';
  style.textContent = `*, *::before, *::after {
    -webkit-text-fill-color: transparent !important; -webkit-text-stroke-color: transparent !important;
    text-shadow: none !important; text-decoration-color: transparent !important; transition: none !important }
    svg text, svg text * { fill: transparent !important; stroke: transparent !important }`;
}"""
_SHOW = "() => document.getElementById('reelskit-no-letters')?.remove()"


def _quoted(text: str) -> str:
    words = " ".join(text.split())
    return words if len(words) <= QUOTE else f"{words[:QUOTE].rstrip()}..."


def _step(duration: float) -> float:
    return max(CONTRAST_STEP_S, duration / MAX_CONTRAST_MOMENTS)


def _lines(spec: film.FilmSpec, name: str, block: Scene) -> Iterator[contrast.Ink]:
    """Return the area of each line of a text, with its color and its outline."""
    fonts = load_fonts(spec, Path.cwd())
    plain = replace(block, plate=None, outline=None, shadow=None)
    areas = plain.areas(line_widths(block, fonts[block.font or spec.font]), spec.ratio.width)
    color, alpha = contrast.parse_color(block.color)
    ink = contrast.Ink(f'{name} "{_quoted(block.text)}"', (0, 0, 0, 0), color, block.size, alpha)
    if outline := block.outline:
        ink = ink._replace(outline=contrast.parse_color(outline.color)[0], outline_alpha=outline.opacity)
    for area in areas:
        yield ink._replace(box=(area.left, area.top, area.width, area.height))


def _film(path: Path, settings: Settings, given: Given) -> list[contrast.Finding]:
    loaded = film.load_spec(path, settings.ratio, given, platform=settings.platform)
    if loaded.composition is not None:
        raise ValueError("the texts of a composition cannot be measured, check them on reels frames")
    spec = replace(loaded, fps=settings.fps)
    checks.require_renderable(spec)
    step = max(1, round(_step(spec.duration_s) * spec.fps))
    shown: dict[int, list[contrast.Ink]] = {}
    for name, block in (spec.blocks | caption_blocks(spec, Path.cwd())).items():
        frames = block.frames(spec.fps)
        first = max(frames.start, math.ceil((block.start + animation.enter_length(block)) * spec.fps))
        leaves = math.floor((block.end - animation.exit_length(block)) * spec.fps)
        end = min(frames.stop, round(spec.duration_s * spec.fps)) - 1
        if end < frames.start:
            continue
        last = max(frames.start, min(end, leaves))
        lines = list(_lines(spec, name, block))
        for frame in contrast.moments(min(first, last), last, step):
            shown.setdefault(int(frame), []).extend(lines)
    found: list[contrast.Finding] = []
    with work_folder("reels-contrast-") as folder:
        files = ffmpeg.stills(spec, Path.cwd(), sorted(shown), folder, letters=False) if shown else []
        for frame, file in zip(sorted(shown), files, strict=True):
            picture = contrast.read_picture(file, spec.ratio.width, spec.ratio.height)
            found += [f for ink in shown[frame] if (f := contrast.measure(ink, picture, frame / spec.fps))]
    return found


def _inks(box: TextBox) -> Iterator[contrast.Ink]:
    """Return the lines of a text of a page. A text that is still fading in or out is left for a later moment."""
    for part in box.parts:
        color, alpha = contrast.parse_color(part["color"])
        if part["opacity"] < FULL_OPACITY or not alpha:
            continue
        area = part["left"], part["top"], part["right"] - part["left"], part["bottom"] - part["top"]
        ink = contrast.Ink(f'"{_quoted(box.text)}"', area, color, part["size"], alpha)
        if part["outline"]:
            outline, opacity = contrast.parse_color(part["outline"])
            ink = ink._replace(outline=outline, outline_alpha=opacity)
        yield ink


def _motion(path: Path, settings: Settings, given: Given) -> list[contrast.Finding]:
    spec = motion.load_spec(path, settings.ratio, given)
    checks.require_renderable(spec)
    last = max(0.0, spec.duration - 1 / spec.fps)
    seconds = [round(second, 3) for second in contrast.moments(0, last, _step(spec.duration))]

    def read(camera: Camera) -> list[contrast.Finding]:
        found: list[contrast.Finding] = []
        with work_folder("reels-contrast-") as folder:
            shot = folder / "background.png"
            for second in seconds:
                inks = [ink for box in moment_at(spec, camera, second).boxes for ink in _inks(box)]
                if not inks:
                    continue
                camera.ask(second, _HIDE)
                shot.write_bytes(camera.photograph(second))
                camera.ask(second, _SHOW)
                picture = contrast.read_picture(shot, spec.width, spec.height)
                found += [f for ink in inks if (f := contrast.measure(ink, picture, second))]
        return found

    return survey(spec, Path.cwd(), read)


def _message(finding: contrast.Finding) -> str:
    return (
        f"{finding.name}: contrast {finding.contrast:.1f}:1 at {finding.second:g} s on "
        f"{contrast.as_hex(finding.behind)}, it needs {finding.needed:g}:1 (APCA Lc {finding.apca:g}), "
        f"change its color or put a {contrast.better_color(finding)} plate behind it"
    )


def _contrast(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    path = checks.require_engine_file(project)
    motion_film = path.name.endswith("motion.json")
    fps = motion.load_spec(path).fps if motion_film else None
    settings = resolve(project, Choice(fps, "1080p", ratio=args.ratio))
    for problem in settings.footage_warnings:
        console.warning(problem)
    found = (_motion if motion_film else _film)(path, settings, params.given(args))
    texts = contrast.worst(found)
    console.provide(
        texts=[
            {
                "text": f.name,
                "at_s": round(f.second, 3),
                "contrast": round(f.contrast, 2),
                "needed": f.needed,
                "apca_lc": f.apca,
                "readable": f.readable,
            }
            for f in texts
        ]
    )
    problems = [_message(finding) for finding in texts if not finding.readable]
    if not texts:
        print("Note: no text was found to measure.")
        return 0
    return console.report(problems, f"{len(texts)} texts have enough contrast on the picture behind them")


def register(commands: Commands) -> None:
    command = commands.add_parser("contrast", help="measure the contrast of the texts on the real picture")
    command.add_argument("project_dir", type=Path)
    ratio.add_option(command)
    params.add_options(command)
    command.set_defaults(handler=_contrast)
