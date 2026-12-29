"""``reels kit``: one folder with everything that an upload form asks for, and a checklist for a person."""

from __future__ import annotations

import argparse
import shutil
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console, export_plan
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.delivery.freshness import changed_input
from reelskit.delivery.output import replacing
from reelskit.delivery.platform_limits import film_conflicts
from reelskit.delivery.post_text import post_file, post_notes
from reelskit.delivery.profiles import PLATFORMS
from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.settings import own_ratio, read_json
from reelskit.film import spec as film_spec
from reelskit.project import captions, mask, versions
from reelskit.project import credits as film_credits
from reelskit.project.config import film_length
from reelskit.project.results import claim_results, finished_film
from reelskit.project.subtitles import subrip
from reelskit.project.used_assets import used_assets
from reelskit.shell import quoted

FOLDER = "kit"
CHECKLIST = "checklist.md"
ALT_TEXT = "alt.md"
PERSON_CHECKS = (
    "Music rights: you may use the music and sounds on every platform that you post to",
    "AI label: turn on the label of the platform when AI made people, voices or scenes that look real",
    "Spelling: read the post text, the alternative text and the captions once more",
    "Date: dates, prices and offers are still true on the day that you post",
)


class Kit:
    """The files of one folder, and the lines of its checklist that are not done."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.files: list[str] = []
        self.missing: list[str] = []

    def missed(self, problem: str) -> None:
        console.warning(f"kit: {problem}")
        self.missing.append(problem)

    def write(self, name: str, text: str) -> None:
        with replacing(self.folder / name) as unfinished:
            unfinished.write_text(f"{text.strip()}\n", encoding="utf-8", newline="\n")
        self.files.append(name)

    def copy(self, source: Path, name: str) -> None:
        with replacing(self.folder / name) as unfinished:
            versions.link_or_copy(source, unfinished) if source.suffix == ".mp4" else shutil.copyfile(
                source, unfinished
            )
        self.files.append(name)


def _add_film(kit: Kit, project: Path) -> Path | None:
    film = finished_film(project)
    if not film.is_file():
        kit.missed(f"no film, run `reels render {quoted(project)}` and then this command again")
        return None
    if changed := changed_input(project, film, Path.cwd()):
        kit.missed(f"the film is older than {changed}, render it again")
    kit.copy(film, film.name)
    return film


def _add_cover(kit: Kit, project: Path, film: Path | None) -> None:
    """Take the cover of ``reels cover``, or else the middle of the finished film."""
    saved = finished_film(project).with_name("cover.png")
    if saved.is_file():
        if changed := changed_input(project, saved, Path.cwd()):
            kit.missed(f"the cover is older than {changed}, run `reels cover` again")
        kit.copy(saved, "cover.png")
    elif film is None:
        kit.missed("no cover, render the film or run `reels cover`")
    else:
        middle = (film_length(project) or 0) / 2
        with replacing(kit.folder / "cover.png") as unfinished:
            run_ffmpeg("-ss", f"{middle:g}", "-i", film, "-frames:v", "1", "-update", "1", unfinished)
        kit.files.append("cover.png")
        kit.missed(f"the cover is the middle of the film, choose a better moment with `reels cover {quoted(project)}`")


def _add_captions(kit: Kit, project: Path, engine: Path) -> None:
    spec = film_spec.load_spec(engine) if engine.name == "film.json" else None
    file = Path(spec.captions.file) if spec and spec.captions else engine.with_name(captions.FILE_NAME)
    if file.is_file():
        kit.write("captions.srt", subrip(mask.captions_of(file, engine.parent)))
    else:
        kit.missed("no captions, add them when somebody speaks in the film")


def _add_texts(kit: Kit, project: Path, platforms: Sequence[str]) -> None:
    for name in platforms:
        source = post_file(project, name)
        if source is None:
            kit.missed(f"no post text for {name}, write {(project / 'publish.md').as_posix()}")
        elif source.name not in kit.files:
            kit.copy(source, source.name)
    for note in post_notes(project, platforms):
        kit.missed(note)
    if (project / ALT_TEXT).is_file():
        kit.copy(project / ALT_TEXT, "alt-text.md")
    else:
        kit.missed(f"no alternative text, write {(project / ALT_TEXT).as_posix()}")


def _add_credits(kit: Kit, engine: Path, own: bool) -> list[str]:
    """Write the credits and return the names of the music files."""
    used = used_assets(engine, Path.cwd())
    for _, name in used.unresolved:
        kit.missed(f"cannot find '{name}', add its credit by hand")
    if used.unresolved and not used.files:
        return []
    found = film_credits.review(used.files, Path.cwd(), own)
    for problem in (*found.problems, *found.warnings):
        kit.missed(problem)
    if not found.problems:
        kit.write("credits.txt", film_credits.full_text(found.credits))
    return [item.title for item in found.credits if item.kind == "music"]


def _checklist(kit: Kit, platforms: Sequence[str], music: Sequence[str]) -> str:
    files = [f"- [x] {name}" for name in kit.files]
    missing = [f"- [ ] {problem}" for problem in kit.missing] or ["- [x] nothing is missing"]
    checks = [f"- [ ] {check}" for check in PERSON_CHECKS]
    if music:
        checks[0] += f" ({', '.join(music)})"
    if "youtube" in platforms:
        checks.append("- [ ] Title: YouTube asks for one, write it in the upload form")
    lines = [f"# Before you post on {', '.join(platforms)}", "", "Nothing was published. A person posts the film.", ""]
    lines += ["## In this folder", "", *files, "", "## To fix", "", *missing, "", "## Check yourself", "", *checks]
    return "\n".join(lines)


def _kit(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    engine = require_engine_file(project)
    platforms = export_plan.platforms(args)
    ratio = own_ratio(read_json(project / "data" / "reel.json"))
    kit = Kit(claim_results(project) / FOLDER)
    kit.folder.mkdir(parents=True, exist_ok=True)
    old = {file.name for file in kit.folder.iterdir() if file.is_file()}
    film = _add_film(kit, project)
    if film is not None:
        for name in platforms:
            for conflict in film_conflicts(PLATFORMS[name], ratio, film_length(project)):
                kit.missed(conflict)
    _add_cover(kit, project, film)
    _add_captions(kit, project, engine)
    _add_texts(kit, project, platforms)
    music = _add_credits(kit, engine, args.own)
    for name in sorted(old - set(kit.files) - {CHECKLIST}):
        kit.missed(f"{name} in the folder is from an earlier run, delete it")
    kit.write(CHECKLIST, _checklist(kit, platforms, music))
    console.provide(folder=str(kit.folder), files=kit.files, to_fix=kit.missing)
    state = f"{len(kit.missing)} to fix" if kit.missing else "nothing is missing"
    console.success(f"saved the kit with {len(kit.files)} files, {state}: {kit.folder}")
    console.show(f"Read {kit.folder / CHECKLIST} before you post")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("kit", help="collect everything for one post in out/kit/, it publishes nothing")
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
    command.set_defaults(handler=_kit)
