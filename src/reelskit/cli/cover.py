from __future__ import annotations

import argparse
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from reelskit.cli import checks, console, json_data
from reelskit.cli.arguments import Commands
from reelskit.delivery import stills
from reelskit.delivery.file_type import refuse_folder
from reelskit.delivery.profiles import SIZES, Size
from reelskit.delivery.settings import Choice, Settings, resolve
from reelskit.delivery.text_frame import TextFrame
from reelskit.delivery.timing import Span, frame_at, require_moment
from reelskit.film import spec as film
from reelskit.film import text_frames as film_frames
from reelskit.film.providers import require_provider
from reelskit.motion import spec as motion
from reelskit.motion import text_frames as motion_frames
from reelskit.project import cover_check, cover_sheet
from reelskit.project.cover_check import Cover
from reelskit.standards import MAX_COMPARED_COVERS

type Moments = Sequence[float | None]

OWN_COVER = None


def _motion_covers(path: Path, moments: Moments, folder: Path, size: Size) -> list[TextFrame]:
    spec = motion.load_spec(path)
    times = [second for second in moments if second is not OWN_COVER]
    for second in times:
        require_moment(second, spec.duration)
    checks.require_renderable(spec)
    found = motion_frames.text_frames(spec, Path.cwd(), times, folder / "film", size) if times else []
    if spec.cover is not None and OWN_COVER in moments:
        page = replace(spec, page=spec.cover)
        found += motion_frames.text_frames(page, Path.cwd(), [0], folder / "own", size)
    return found


def _film_cover(spec: film.FilmSpec, frame: Span, folder: Path, size: Size) -> TextFrame:
    """Draw one cover, also at the output size. The page of a composition does not name its texts."""
    folder.mkdir(parents=True)
    picture = require_provider(spec.provider).still(spec, Path.cwd(), frame, folder / "cover.png", size)
    if spec.composition is not None:
        return TextFrame(picture, picture, picture, *spec.size)
    return replace(film_frames.text_frames(spec, Path.cwd(), [frame.first], folder)[0], output=picture)


def _film_covers(path: Path, moments: Moments, folder: Path, settings: Settings) -> list[TextFrame]:
    spec = replace(film.load_spec(path), fps=settings.fps)
    frames = [frame_at(second, spec.duration_s, spec.fps) for second in moments if second is not OWN_COVER]
    checks.require_renderable(spec)
    if len(frames) == len(moments) == 1:
        return [_film_cover(spec, frames[0], folder / "film", settings.size)]
    numbers = [frame.first for frame in frames]
    found = film_frames.text_frames(spec, Path.cwd(), numbers, folder / "film") if frames else []
    if spec.cover_film is not None and OWN_COVER in moments:
        found.append(_film_cover(spec.cover_film, Span(0, 1, spec.fps), folder / "own", settings.size))
    return found


def _examine(path: Path, moments: Moments, folder: Path, settings: Settings) -> list[Cover]:
    if path.name == "motion.json":
        frames = _motion_covers(path, moments, folder, settings.size)
    else:
        frames = _film_covers(path, moments, folder, settings)
    return [cover_check.examine(second, frame) for second, frame in zip(moments, frames, strict=True)]


def _values(covers: Sequence[Cover]) -> list[dict[str, object]]:
    return [json_data.cover(number, cover) for number, cover in enumerate(covers, start=1)]


def _load(path: Path) -> motion.MotionSpec | film.FilmSpec:
    return motion.load_spec(path) if path.name == "motion.json" else film.load_spec(path)


def _moments(path: Path, chosen: Sequence[float]) -> Moments:
    """Return the moments to draw. The cover of its own stands in for a missing one and joins every comparison."""
    has_own = _load(path).cover is not None
    if not chosen and not has_own:
        raise ValueError(f"choose a moment with --at, {path.name} has no cover of its own")
    moments = [*dict.fromkeys(chosen), *([OWN_COVER] if has_own and len(chosen) != 1 else [])]
    if len(moments) > MAX_COMPARED_COVERS:
        raise ValueError(f"{len(moments)} covers do not fit on one picture, choose {MAX_COMPARED_COVERS} or fewer")
    return moments


def _choice(path: Path, size: str | None) -> Choice:
    """A picture of a page needs no frame rate, so an open one must not start the analysis of the footage."""
    return Choice(motion.load_spec(path).fps if path.name == "motion.json" else None, size)


def _row(number: int, cover: Cover) -> list[str]:
    largest, lowest = cover.largest, cover.lowest
    readable = sum(map(cover.is_readable, cover.frame.texts))
    return [
        str(number),
        cover.name,
        f"{largest.size:.0f} px" if largest else "-",
        f"{readable} of {len(cover.frame.texts)}",
        str(lowest) if lowest else "-",
        f"{cover.edge_width:.1f} px" if cover.edge_width is not None else "-",
    ]


def _compare(args: argparse.Namespace, path: Path, moments: Moments, folder: Path) -> int:
    if args.grid or args.size:
        raise ValueError("--grid and --size belong to one cover, so give only one moment with them")
    out: Path = args.out or args.project_dir / "out" / "covers.png"
    stills.require_format(out)
    settings = resolve(args.project_dir, _choice(path, "1080p"))
    covers = _examine(path, moments, folder, settings)
    headers = "cover", "moment", "largest text", "texts readable in a grid", "lowest contrast", "edge width"
    table = console.table(headers, [_row(number, cover) for number, cover in enumerate(covers, start=1)])
    console.show(table, covers=_values(covers))
    for number, cover in enumerate(covers, start=1):
        for problem in cover_check.problems(cover):
            console.warning(f"cover {number}: {problem}")
    console.success(f"saved {len(covers)} covers side by side: {cover_sheet.save_sheet(covers, out)}")
    own = ", or without --at for the own cover" if OWN_COVER in moments else ""
    console.show(f"Save the best one with its moment, such as: reels cover {args.project_dir} --at {moments[0]:g}{own}")
    return 0


def _save(args: argparse.Namespace, path: Path, moments: Moments, folder: Path) -> int:
    out: Path = args.out or args.project_dir / "out" / "cover.png"
    if args.grid:
        refuse_folder(stills.grid_file(out), stills.FORMATS)
    stills.require_format(out)
    settings = resolve(args.project_dir, _choice(path, args.size))
    console.provide(at_s=moments[0], settings=json_data.render_settings(settings))
    for problem in settings.footage_warnings:
        console.warning(problem)
    covers = _examine(path, moments, folder, settings)
    console.provide(covers=_values(covers))
    cover = covers[0]
    for problem in cover_check.problems(cover):
        console.warning(problem)
    picture = cover.frame.output or cover.frame.picture
    console.success(f"saved the cover, {settings.size}: {stills.export(picture, out)}")
    if args.grid:
        grid = stills.export(picture, stills.grid_file(out), grid=True)
        console.success(f"saved the part visible in a 3:4 profile grid: {grid}")
    return 0


def _cover(args: argparse.Namespace) -> int:
    path = checks.require_engine_file(args.project_dir)
    moments = _moments(path, args.at)
    with tempfile.TemporaryDirectory(prefix="reels-cover-") as temporary:
        return (_save if len(moments) == 1 else _compare)(args, path, moments, Path(temporary))


def register(commands: Commands) -> None:
    cover = commands.add_parser("cover", help="save one sharp frame as a cover image, or compare several moments")
    cover.add_argument("project_dir", type=Path)
    moments = "moment of the film, several ones are compared on one picture (default: the cover in the film file)"
    cover.add_argument("--at", type=float, nargs="+", default=[], metavar="SECOND", help=moments)
    cover.add_argument("--out", type=Path, help="PNG or JPEG file (default: out/cover.png or out/covers.png)")
    cover.add_argument("--size", choices=tuple(SIZES), help="output size (default: project or recommendation)")
    cover.add_argument("--grid", action="store_true", help="also save the part that a 3:4 profile grid shows")
    cover.set_defaults(handler=_cover)
