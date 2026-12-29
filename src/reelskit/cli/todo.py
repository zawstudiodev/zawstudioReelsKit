"""``reels todo``: what a project still misses before it is ready to publish. It changes nothing."""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Sequence
from pathlib import Path

from reelskit.cli import console, export_plan
from reelskit.cli.arguments import Commands
from reelskit.delivery.freshness import changed_input
from reelskit.delivery.platform_limits import film_conflicts
from reelskit.delivery.post_text import post_file, post_notes
from reelskit.delivery.profiles import PLATFORMS
from reelskit.delivery.settings import engine_file, own_ratio, read_json
from reelskit.film import spec as film_spec
from reelskit.project import captions
from reelskit.project import credits as film_credits
from reelskit.project.config import film_length
from reelskit.project.overview import read_project
from reelskit.project.results import finished_film
from reelskit.project.used_assets import used_assets
from reelskit.shell import quoted

MARK = "[to be completed"
TEXTS = ("brief.md", "publish.md", "publish.*.md", "alt.md", "data/*.json")
DONE = ("approved", "published")


def _marks(project: Path) -> Iterator[str]:
    for pattern in TEXTS:
        for file in sorted(project.glob(pattern)):
            if count := file.read_text(encoding="utf-8-sig", errors="replace").casefold().count(MARK):
                yield f"{file.relative_to(project).as_posix()}: {count} marked {MARK}], fill them in"


def _check(project: Path) -> Iterator[str]:
    found = read_project(project)
    command = f"`reels check {quoted(project)}`"
    if found.problem:
        yield f"the project cannot be read: {found.problem}"
    if found.check is None:
        yield f"never checked, run {command}"
    elif found.check.outdated:
        yield f"changed after the last check, run {command}"
    elif found.check.result == "failed":
        yield f"the last check failed, run {command}"


def _film(project: Path, platforms: Sequence[str]) -> Iterator[str]:
    film = finished_film(project)
    if not film.is_file():
        yield f"no film, run `reels render {quoted(project)}`"
    elif changed := changed_input(project, film, Path.cwd()):
        yield f"the film is older than {changed}, render it again"
    else:
        ratio = own_ratio(read_json(project / "data" / "reel.json"))
        for name in platforms:
            yield from film_conflicts(PLATFORMS[name], ratio, film_length(project))
    cover = film.with_name("cover.png")
    if not cover.is_file():
        yield f"no cover, run `reels cover {quoted(project)}`"
    elif changed := changed_input(project, cover, Path.cwd()):
        yield f"the cover is older than {changed}, run `reels cover` again"


def _texts(project: Path, platforms: Sequence[str]) -> Iterator[str]:
    if without := [name for name in platforms if post_file(project, name) is None]:
        yield f"no post text for {', '.join(without)}, write {(project / 'publish.md').as_posix()}"
    yield from post_notes(project, platforms)
    if not (project / "alt.md").is_file():
        yield f"no alternative text, write {(project / 'alt.md').as_posix()}"


def _captions_and_credits(project: Path, engine: Path, own: bool) -> Iterator[str]:
    spec = film_spec.load_spec(engine) if engine.name == "film.json" else None
    file = Path(spec.captions.file) if spec and spec.captions else engine.with_name(captions.FILE_NAME)
    if not file.is_file():
        yield "no captions, add them when somebody speaks in the film"
    used = used_assets(engine, Path.cwd())
    for _, name in used.unresolved:
        yield f"cannot find '{name}', so its license is not known"
    if used.files:
        found = film_credits.review(used.files, Path.cwd(), own)
        yield from (*found.problems, *found.warnings)


def missing(project: Path, platforms: Sequence[str], own: bool = False) -> list[str]:
    """Return one line for every thing to do. A part that cannot be read becomes a line too."""
    engine = engine_file(project)
    parts = [_marks(project), _check(project), _texts(project, platforms)]
    if engine is not None:
        parts += [_film(project, platforms), _captions_and_credits(project, engine, own)]
    found = [] if engine is not None else ["no film file, write data/film.json or data/motion.json"]
    for part in parts:
        try:
            found.extend(part)
        except (OSError, ValueError) as error:
            found.append(str(error))
    status = read_project(project).owner_status
    if status not in DONE:
        found.append(f"not approved by a person, then run `reels status {quoted(project)} approved`")
    return list(dict.fromkeys(found))


def _todo(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    if not project.is_dir():
        raise FileNotFoundError(f"there is no project folder {project}")
    found = missing(project, export_plan.platforms(args), args.own)
    console.provide(to_do=found)
    for line in found:
        console.show(f"- [ ] {line}")
    if not found:
        console.success("nothing is missing, watch the film once more before you post it")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("todo", help="list what a project still misses before it can be published")
    command.add_argument("project_dir", type=Path)
    command.add_argument(
        "--platform",
        type=export_plan.platform_list,
        metavar="LIST",
        help="platforms with commas between them (default: platform in reel.json)",
    )
    command.add_argument(
        "--own", action="store_true", help="you made all files that are not in work/assets and have no license"
    )
    command.set_defaults(handler=_todo)
