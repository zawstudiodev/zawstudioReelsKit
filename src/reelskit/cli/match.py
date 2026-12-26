"""``reels match``: brings the colors of one clip close to another one and shows the clip before and after."""

from __future__ import annotations

import argparse
import tempfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.delivery import stills
from reelskit.delivery.output import require_unused
from reelskit.film import color_match
from reelskit.film import spec as film
from reelskit.film.clip_look import Correction, Look, look_at, lut_problems
from reelskit.motion import spec as motion
from reelskit.project.backup import replace_file
from reelskit.project.json_edit import set_list


@dataclass(frozen=True, slots=True)
class _Column:
    """One clip on the picture, with the name that the film files use for it."""

    name: str
    pictures: color_match.Pictures

    def __str__(self) -> str:
        look = self.pictures.look
        changes = ["its correction"] * bool(look.correction) + [look.lut.name if look.lut else ""]
        return f"{self.name} with {text}" if (text := " and ".join(filter(None, changes))) else f"{self.name} as it is"


def _film(path: Path) -> film.FilmSpec | motion.MotionSpec:
    if path.name == "motion.json":
        return motion.load_spec(path)
    spec = film.load_spec(path)
    if spec.composition:
        raise ValueError("the clips of this film are in its HTML file, so film.json cannot change their colors")
    return spec


def _name(file: Path) -> str:
    """Return the path of a file as the film files write it."""
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {file}")
    root, path = Path.cwd().resolve(), file.resolve()
    return (path.relative_to(root) if path.is_relative_to(root) else path).as_posix()


def _column(clip: Path, folder: Path, look: Look) -> _Column:
    color_match.take_pictures(clip, folder)
    return _Column(_name(clip), color_match.Pictures(folder, look))


def _find(clip: _Column, other: _Column) -> Correction:
    """Compare the clip as it is with the other one as the film corrects it, both without a LUT."""
    corrected = Look(other.pictures.look.correction)
    target = color_match.measure(replace(other.pictures, look=corrected), other.name)
    found = color_match.match(clip.name, color_match.measure(clip.pictures, clip.name), target)
    values = asdict(found.correction)
    text = "exposure {exposure:+g} stops, contrast {contrast:g}, red {red:g}, blue {blue:g}".format_map(values)
    console.show(f"{clip.name}: {text}", correction=values)
    if found.limited:
        names = ", ".join(found.limited)
        console.warning(f"the clips differ too much for a simple correction, which stops at the limit of {names}")
    return found.correction


def _save(path: Path, old: tuple[Correction, ...], new: Correction) -> None:
    """Write the correction into the film file, instead of an earlier one for the same clip."""
    others = [item for item in old if Path(item.file).resolve() != Path(new.file).resolve()]
    text = set_list(path.read_bytes().decode("utf-8"), "corrections", [asdict(item) for item in [*others, new]])
    copy = replace_file(path, text.encode("utf-8"))
    console.wrote(copy)
    console.success(f"correction saved in {path}, the old file is {copy.name}")


def _compare(
    args: argparse.Namespace, spec: film.FilmSpec | motion.MotionSpec, lut: str | None, out: Path
) -> Correction | None:
    """Save the picture and return the correction when there is another clip to compare with."""
    root, found = Path.cwd(), None
    with tempfile.TemporaryDirectory(prefix="reels-match-") as temporary:
        folder = Path(temporary)
        clip, look = _column(args.clip, folder / "clip", Look()), look_at(args.clip, root, spec.corrections, lut)
        others: list[_Column] = []
        if args.to:
            others = [_column(args.to, folder / "other", look_at(args.to, root, spec.corrections, lut))]
            found = _find(clip, others[0])
            look = replace(look, correction=found)
        columns = [clip, _Column(clip.name, replace(clip.pictures, look=look)), *others]
        color_match.save_sheet([column.pictures for column in columns], folder / "match.png")
        console.success(f"saved the comparison: {stills.export(folder / 'match.png', out)}")
    console.show(f"from left to right: {', '.join(map(str, columns))}")
    return found


def _match(args: argparse.Namespace) -> int:
    if args.to is None and args.lut is None:
        raise ValueError("name another clip with --to or a LUT with --lut")
    path = require_engine_file(args.project_dir)
    spec = _film(path)
    lut = _name(args.lut) if args.lut else spec.lut
    if problems := lut_problems(Path.cwd(), lut):
        raise ValueError(problems[0])
    out: Path = args.out or args.project_dir / "out" / "match.png"
    stills.require_format(out)
    require_unused(out, [file for file in (args.clip, args.to, args.lut) if file])
    found = _compare(args, spec, lut, out)
    if found:
        _save(path, spec.corrections, found)
    if lut != spec.lut:
        console.show(f'To use the LUT in the film, write "lut": "{lut}" into {path}')
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("match", help="correct the colors of a clip so that it fits another clip")
    command.add_argument("project_dir", type=Path)
    command.add_argument("clip", type=Path, help="video file of the film that gets the correction")
    command.add_argument("--to", type=Path, metavar="CLIP", help="video file with the colors to reach")
    command.add_argument("--lut", type=Path, metavar="FILE", help="show this .cube file instead of the one of the film")
    command.add_argument("--out", type=Path, help="picture with before and after (default: out/match.png)")
    command.set_defaults(handler=_match)
