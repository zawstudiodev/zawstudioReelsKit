from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path

from reelskit import doctor
from reelskit.cli import console, json_data, params, platforms, ratio, safe_area
from reelskit.cli.arguments import Commands
from reelskit.cli.beats import show_distances
from reelskit.cli.checks import name_access
from reelskit.cli.overview import record_check
from reelskit.defaults import choose
from reelskit.delivery.platform_limits import film_conflicts
from reelskit.delivery.profiles import AUTO, CONTENT, PLATFORMS, RATIOS, VERTICAL
from reelskit.delivery.settings import engine_file, read_json, target_platform
from reelskit.motion.spec import load_spec
from reelskit.project import workspace
from reelskit.project.config import check_project, film_length, warnings
from reelskit.project.from_photos import from_photos
from reelskit.project.loudness_target import planned_target
from reelskit.project.scaffold import path_from_run_folder, run_folder, scaffold, slug_from
from reelskit.shell import quoted


def _next_steps(project: Path) -> str:
    """Tell how to get from a new project to a film, starting with what this computer or folder still needs."""
    folder, path = run_folder(project), path_from_run_folder(project)
    argument = quoted(path)
    steps = [
        f"run `reels render {argument}`",
        "fill in brief.md and change the animation in film/",
        f"run `reels check {argument}` before the next render",
    ]
    if not doctor.check_packages().ok:
        steps.insert(0, "run `reels doctor` and install what it names, because the sample animation needs it")
    if folder != Path.cwd():
        steps.insert(0, f"open a terminal in {folder}, because reels finds this film only from there")
    return "\n".join(f"  {number}. {step}" for number, step in enumerate(steps, 1))


def _slideshow_steps(project: Path) -> str:
    """Tell how to get from a new slideshow to the finished file."""
    folder, argument = run_folder(project), quoted(path_from_run_folder(project))
    steps = [
        "write license and source of each picture in work/assets/manifest.json",
        f"run `reels check {argument}`",
        f"run `reels frames {argument}` and look at the pictures",
        f"run `reels render {argument}` when the frames are right",
    ]
    if not doctor.check_packages().ok:
        steps.insert(0, "run `reels doctor` and install what it names, because the slideshow needs it")
    if folder != Path.cwd():
        steps.insert(0, f"open a terminal in {folder}, because reels finds this film only from there")
    return "\n".join(f"  {number}. {step}" for number, step in enumerate(steps, 1))


def _from_photos(args: argparse.Namespace) -> int:
    root: Path | None = args.projects_root
    slug = args.slug or slug_from(args.from_photos.resolve().name)
    platform = args.platform or choose("platform").value
    if root is None:
        workspace.prepare(Path.cwd())
    made = from_photos(args.from_photos, root or workspace.PROJECTS, slug, args.content, platform)
    console.success(f"project created: {made.project}")
    platforms.explain(target_platform(read_json(made.project / "data" / "reel.json")))
    if made.left_out:
        console.warning(f"left out, the film cannot show these files: {', '.join(made.left_out)}")
    console.warning(f"{len(made.pictures)} pictures have no license yet, do not publish the film before you know it")
    size = f"{len(made.pictures)} pictures, {made.duration:g} s"
    print(f"It has a slideshow of {size}. Next steps:\n{_slideshow_steps(made.project)}")
    return 0


def _init(args: argparse.Namespace) -> int:
    if args.from_photos:
        return _from_photos(args)
    if not args.slug:
        raise ValueError("name the new project, for example `reels init my-first-film`")
    root: Path | None = args.projects_root
    target = scaffold(root or workspace.PROJECTS, args.slug, args.content, args.platform)
    if root is None:
        workspace.prepare(Path.cwd())
    console.success(f"project created: {target}")
    platform = target_platform(read_json(target / "data" / "reel.json"))
    platforms.explain(platform)
    for conflict in film_conflicts(platform, VERTICAL, film_length(target)):
        print(f"Note: {conflict}, so make the sample film longer.")
    print(f"It already has a short sample film. Next steps:\n{_next_steps(target)}")
    return 0


def _check(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    ratios, given = ratio.to_check(args), params.given(args)
    found = ratio.find_in(ratios, partial(check_project, project, given=given))
    problems = ratio.messages(found)
    motion = project / "data" / "motion.json"
    if not problems and motion.is_file():
        name_access(load_spec(motion))
    if not problems and (path := engine_file(project)):
        params.choose(args, path)
    notes = [] if problems else ratio.messages(ratio.find_in(ratios, partial(warnings, project, given=given)))
    for note in notes:
        console.warning(note)
    target = None if problems else planned_target(project)
    if target:
        console.success(f"loudness {target}")
    if args.beats and not problems:
        show_distances(project)
    if args.deep and not problems:
        found = safe_area.film_problems(project, ratios, given)
        problems = ratio.messages(found)
    elif not problems:
        safe_area.name_unchecked(project, ratios)
    console.provide(**json_data.checked_project(project, ratios, problems, notes, target))
    if not given and not ratio.is_other(project, ratios[0]):
        record_check(project, found[ratios[0]])
    shapes = f" for {', '.join(item.name for item in ratios)}" if args.ratio else ""
    return console.report(problems, f"configuration and margins are valid{shapes}")


def register(commands: Commands) -> None:
    init = commands.add_parser("init", help="create a new reel project with a sample film, or from pictures")
    init.add_argument("slug", nargs="?", help="folder name, e.g. summer-in-gdansk")
    photos_help = "make a slideshow of the pictures of a folder, in the order of their names"
    init.add_argument("--from-photos", type=Path, metavar="FOLDER", help=photos_help)
    init.add_argument("--projects-root", type=Path, help="folder with projects (default: work/projects)")
    init.add_argument("--content", choices=(AUTO, *CONTENT), default=AUTO, help="kind of film, see `reels profiles`")
    init.add_argument("--platform", choices=tuple(PLATFORMS), help=platforms.CHOICE_HELP)
    init.set_defaults(handler=_init)

    check = commands.add_parser("check", help="check the configuration and margins of a project")
    check.add_argument("project_dir", type=Path)
    check.add_argument("--deep", action="store_true", help="also look for text outside the safe area of motion.json")
    choices = (*RATIOS, ratio.ALL)
    check.add_argument("--ratio", choices=choices, help="shape to check, or all of them (default: format in reel.json)")
    check.add_argument("--beats", action="store_true", help="show how far the scene changes are from the beats")
    params.add_options(check)
    check.set_defaults(handler=_check)
