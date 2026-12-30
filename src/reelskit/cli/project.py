from __future__ import annotations

import argparse
import sys
from datetime import date
from functools import partial
from pathlib import Path

from reelskit import doctor, plugins
from reelskit.cli import console, history, json_data, json_output, params, platforms, quiet, ratio, safe_area
from reelskit.cli.arguments import Commands
from reelskit.cli.beats import show_distances
from reelskit.cli.checks import name_access
from reelskit.cli.columns import printable
from reelskit.cli.overview import record_check
from reelskit.defaults import choose
from reelskit.delivery.platform_limits import film_conflicts
from reelskit.delivery.profiles import AUTO, CONTENT, PLATFORMS, RATIOS, VERTICAL
from reelskit.delivery.settings import engine_file, read_json, target_platform
from reelskit.motion.spec import load_spec
from reelskit.project import expiry, language, overview, series, templates, workspace
from reelskit.project.brief import QUESTIONS, answer, load_answers
from reelskit.project.config import check_project, film_length, warnings
from reelskit.project.duplicate import copy_project, rename_project
from reelskit.project.from_photos import from_photos
from reelskit.project.from_script import NO_FONT, from_script
from reelskit.project.loudness_target import planned_target
from reelskit.project.scaffold import new_folder, path_from_run_folder, run_folder, scaffold, slug_from
from reelskit.shell import quoted

_ANSWER_OPTIONS = ("goal", "viewer", "message", "length", "action")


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


def _script_steps(project: Path) -> str:
    """Tell how to get from a text film of a script to the finished file."""
    folder, argument = run_folder(project), quoted(path_from_run_folder(project))
    steps = [
        f"run `reels check {argument}`",
        f"run `reels frames {argument}` and look at every scene",
        f"run `reels render {argument}` when the frames are right",
    ]
    if read_json(project / "data" / "film.json").get("font") == NO_FONT:
        film = f"{path_from_run_folder(project)}/data/film.json"
        steps.insert(0, f"put a TTF or OTF font in work/assets/fonts and name it as font in {film}")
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


def _from_script(args: argparse.Namespace) -> int:
    root: Path | None = args.projects_root
    slug = args.slug or slug_from(args.from_script.stem)
    platform = args.platform or choose("platform").value
    if root is None:
        workspace.prepare(Path.cwd())
    target = from_script(args.from_script, Path.cwd(), root or workspace.PROJECTS, slug, args.content, platform)
    console.success(f"project created: {target}")
    history.record("project_created", target)
    platforms.explain(target_platform(read_json(target / "data" / "reel.json")))
    scenes = read_json(target / "data" / "film.json")
    size = f"{len(scenes['scenes'])} scenes, {scenes['duration_s']:g} s"
    print(f"It has a text film of {size}. Next steps:\n{_script_steps(target)}")
    return 0


def _from_photos(args: argparse.Namespace) -> int:
    root: Path | None = args.projects_root
    slug = args.slug or slug_from(args.from_photos.resolve().name)
    platform = args.platform or choose("platform").value
    if root is None:
        workspace.prepare(Path.cwd())
    made = from_photos(args.from_photos, root or workspace.PROJECTS, slug, args.content, platform)
    console.success(f"project created: {made.project}")
    history.record("project_created", made.project)
    platforms.explain(target_platform(read_json(made.project / "data" / "reel.json")))
    if made.left_out:
        console.warning(f"left out, the film cannot show these files: {', '.join(made.left_out)}")
    console.warning(f"{len(made.pictures)} pictures have no license yet, do not publish the film before you know it")
    size = f"{len(made.pictures)} pictures, {made.duration:g} s"
    print(f"It has a slideshow of {size}. Next steps:\n{_slideshow_steps(made.project)}")
    return 0


def _ask(answers: dict[str, str]) -> None:
    """Ask the questions without an answer, again after a wrong one. An empty line leaves the answer out."""
    print("Six short questions for brief.md. Press Enter to leave one empty.")
    for question in QUESTIONS:
        while question.key not in answers:
            try:
                text = input(f"{question.question} (e.g. {question.example})\n> ")
            except EOFError:
                print(flush=True)
                return
            try:
                answers[question.key] = answer(question.key, text)
            except ValueError as error:
                print(error)


def _brief_answers(args: argparse.Namespace) -> dict[str, str]:
    """Join the answers of the file and of the options, and ask for the rest only when a person can type them."""
    answers = load_answers(args.answers) if args.answers else {}
    named = {key: getattr(args, key) for key in (*_ANSWER_OPTIONS, "platform")}
    answers |= {key: answer(key, value) for key, value in named.items() if value is not None}
    if args.ask:
        if json_output.active() is None and not quiet.active() and sys.stdin.isatty():
            _ask(answers)
        else:
            console.show("No questions were asked without a terminal: give the answers with options or --answers")
    return answers


def _init(args: argparse.Namespace) -> int:
    given = [f"--{key}" for key in _ANSWER_OPTIONS if getattr(args, key) is not None]
    given += ["--ask"] * args.ask + ["--answers"] * (args.answers is not None)
    if args.series and (args.from_script or args.from_photos):
        raise ValueError("--series starts from the sample film or a template, not from a script or pictures")
    if given and (args.from_script or args.from_photos):
        raise ValueError(f"{', '.join(given)} writes the brief of a new sample film, not of a script or pictures")
    if args.from_script:
        return _from_script(args)
    if args.from_photos:
        return _from_photos(args)
    root: Path | None = args.projects_root
    home = root or workspace.PROJECTS
    joined = series.load(series.home_of(home), args.series) if args.series else None
    if joined:
        episode = series.next_episode(joined)
        joined.shared_files()
        args.slug = args.slug or series.episode_name(joined, episode["number"])
    if not args.slug:
        raise ValueError("name the new project, for example `reels init my-first-film`")
    new_folder(home, args.slug)
    if args.template:
        templates.require(args.template)
    answers = _brief_answers(args)
    platform_name = answers.get("platform") or args.platform
    if args.template:
        target = templates.create(home, args.slug, args.template, args.content, platform_name, answers)
    else:
        target = scaffold(home, args.slug, args.content, platform_name, answers)
    if joined:
        files = series.join(joined, episode, target)
        console.show(f"Episode {episode['number']} of {joined.name}, with {len(files)} shared files")
    if root is None:
        workspace.prepare(Path.cwd())
    console.success(f"project created: {target}")
    history.record("project_created", target)
    platform = target_platform(read_json(target / "data" / "reel.json"))
    platforms.explain(platform)
    for conflict in film_conflicts(platform, VERTICAL, film_length(target)):
        print(f"Note: {conflict}, so make the sample film longer.")
    print(f"It already has a short sample film. Next steps:\n{_next_steps(target)}")
    return 0


def _problems_of(project: Path) -> list[str]:
    try:
        return check_project(project)
    except (OSError, ValueError) as error:
        return [str(error)]


def _check_all(args: argparse.Namespace) -> int:
    """Check every project of ``work/projects``. One broken project does not stop the others."""
    if args.deep or args.beats or args.ratio or args.language or params.given(args):
        raise ValueError("--all cannot be used with other options of `reels check`, check that project alone")
    home = workspace.PROJECTS
    found = home.iterdir() if home.is_dir() else []
    projects = sorted(filter(overview.is_project, found), key=lambda folder: folder.name.casefold())
    if not projects:
        console.show(f"No projects in {home.as_posix()}. Create one with `reels init my-first-film`.")
    results = []
    for project in projects:
        problems = _problems_of(project)
        record_check(project, problems)
        results.append({"project": project, "passed": not problems, "problems": problems})
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        line = f"{' '.join(problems[0].split())}{more}" if problems else "passed the check"
        console.row(not problems, f"project {printable(project.name)}", line)
    console.provide(projects=results)
    return 0 if all(result["passed"] for result in results) else 1


def _copy(args: argparse.Namespace) -> int:
    """Take the source as a folder, or as the name of a project next to the place of the new one."""
    root: Path | None = args.projects_root
    home, source = root or workspace.PROJECTS, args.project_dir
    if not source.is_dir() and len(source.parts) == 1:
        source = home / source
    target = copy_project(source, home, args.slug)
    if root is None:
        workspace.prepare(Path.cwd())
    console.success(f"project created: {target}")
    history.record("project_created", target)
    return 0


def _rename(args: argparse.Namespace) -> int:
    """Take the source as a folder, or as the name of a project in the projects folder."""
    source = args.project_dir
    if not source.is_dir() and len(source.parts) == 1:
        source = (args.projects_root or workspace.PROJECTS) / source
    target = rename_project(source, args.slug)
    console.success(f"project renamed to {path_from_run_folder(target)}")
    console.show("films in its results keep the old name, so check and render it again")
    return 0


def examine(args: argparse.Namespace) -> ratio.Found:
    """Check a project, print everything except its problems and return them for every shape."""
    project: Path = args.project_dir
    ratios, given = ratio.to_check(args), params.given(args)
    found = ratio.find_in(ratios, partial(check_project, project, given=given))
    ran, extra = plugins.check_project(project)
    for label in ran:
        console.show(f"the plugin {label} checks this project")
    found[next(iter(found))] += extra
    problems = ratio.messages(found)
    motion = project / "data" / "motion.json"
    if not problems and motion.is_file():
        name_access(load_spec(motion))
    if not problems and (path := engine_file(project)):
        params.choose(args, path)
    notes = [] if problems else ratio.messages(ratio.find_in(ratios, partial(warnings, project, given=given)))
    if not problems and (path := engine_file(project)):
        notes += expiry.film_notes(path, Path.cwd(), date.today())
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
    args.warning_count = len(notes)
    return found


def save_result(args: argparse.Namespace, found: ratio.Found) -> None:
    """Remember the check for ``reels list``, but only when it was about the usual film."""
    own, project = next(iter(found)), args.project_dir
    if not params.given(args) and not ratio.is_other(project, own):
        record_check(project, found[own], getattr(args, "warning_count", 0))


def conclude(args: argparse.Namespace, found: ratio.Found) -> int:
    """Print the problems, or that there are none, and return the exit code."""
    shapes = f" for {', '.join(item.name for item in found)}" if args.ratio else ""
    return console.report(ratio.messages(found), f"configuration and margins are valid{shapes}")


def _check(args: argparse.Namespace) -> int:
    if args.all:
        return _check_all(args)
    if args.language:
        return _check_languages(args)
    found = examine(args)
    save_result(args, found)
    return conclude(args, found)


def _check_languages(args: argparse.Namespace) -> int:
    """Check the film once for each language, so that a longer text of one of them is found."""
    data = args.project_dir / "data"
    codes = language.available(data) if args.language == ratio.ALL else [args.language]
    if not codes:
        raise ValueError(f"there is no texts.<language>.json or captions.<language>.json in {data}")
    problems: list[str] = []
    for code in codes:
        with language.chosen(code):
            found = language.missing(data, code) or ratio.messages(examine(args))
        problems += [f"{code}: {problem}" for problem in found]
    return console.report(problems, f"configuration and margins are valid for {', '.join(codes)}")


def register(commands: Commands) -> None:
    init = commands.add_parser("init", help="create a new reel project with a sample film, from a script or pictures")
    init.add_argument("slug", nargs="?", help="folder name, e.g. summer-in-gdansk")
    source = init.add_mutually_exclusive_group()
    script_help = "make a text film with one scene per heading or paragraph of a Markdown file"
    source.add_argument("--from-script", type=Path, metavar="FILE", help=script_help)
    photos_help = "make a slideshow of the pictures of a folder, in the order of their names"
    source.add_argument("--from-photos", type=Path, metavar="FOLDER", help=photos_help)
    template_help = "start from a template of `reels templates`, or from a folder of your own"
    source.add_argument("--template", metavar="TEMPLATE", help=template_help)
    init.add_argument("--projects-root", type=Path, help="folder with projects (default: work/projects)")
    init.add_argument("--series", metavar="NAME", help="next episode of a series of `reels series`")
    init.add_argument("--content", choices=(AUTO, *CONTENT), default=AUTO, help="kind of film, see `reels profiles`")
    init.add_argument("--platform", choices=tuple(PLATFORMS), help=platforms.CHOICE_HELP)
    init.add_argument("--ask", action="store_true", help="ask six short questions and write the answers to brief.md")
    init.add_argument("--answers", type=Path, metavar="FILE", help="JSON file with the answers, without questions")
    for question in QUESTIONS:
        if question.key in _ANSWER_OPTIONS:
            init.add_argument(f"--{question.key}", help=f"answer for brief.md: {question.question}")
    init.set_defaults(handler=_init)

    copy = commands.add_parser("copy", help="copy a project without its renders, versions and results")
    copy.add_argument("project_dir", type=Path, help="project to copy, as a folder or a name")
    copy.add_argument("slug", help="folder name of the new project")
    copy.add_argument("--projects-root", type=Path, help="folder for the new project (default: work/projects)")
    copy.set_defaults(handler=_copy)

    rename = commands.add_parser("rename", help="give a project another folder name and keep its paths correct")
    rename.add_argument("project_dir", type=Path, help="project to rename, as a folder or a name")
    rename.add_argument("slug", help="new folder name")
    rename.add_argument("--projects-root", type=Path, help="folder that holds the name (default: work/projects)")
    rename.set_defaults(handler=_rename)

    check = commands.add_parser("check", help="check the configuration and margins of a project")
    what = check.add_mutually_exclusive_group(required=True)
    what.add_argument("project_dir", type=Path, nargs="?")
    what.add_argument("--all", action="store_true", help="check every project in work/projects, one line for each")
    check.add_argument("--deep", action="store_true", help="also look for text outside the safe area of motion.json")
    choices = (*RATIOS, ratio.ALL)
    check.add_argument("--ratio", choices=choices, help="shape to check, or all of them (default: format in reel.json)")
    check.add_argument("--language", metavar="CODE", help="check the texts of one language, or of all of them")
    check.add_argument("--beats", action="store_true", help="show how far the scene changes are from the beats")
    params.add_options(check)
    check.set_defaults(handler=_check)
