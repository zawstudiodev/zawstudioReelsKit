from __future__ import annotations

import argparse
from pathlib import Path

from reelskit import doctor
from reelskit.cli import console, json_data, questions, safe_area
from reelskit.cli.arguments import Commands
from reelskit.cli.beats import show_distances
from reelskit.cli.checks import name_access
from reelskit.cli.overview import record_check
from reelskit.delivery.profiles import AUTO, CONTENT, PLATFORMS
from reelskit.motion.spec import load_spec
from reelskit.project import brief, workspace
from reelskit.project.config import check_project, film_length, warnings
from reelskit.project.scaffold import new_folder, path_from_run_folder, run_folder, scaffold


def _change_film(project: Path, answers: brief.Answers) -> str:
    """Say what to change in the sample film, also its length when the brief wants another one."""
    if not any(answers.values()):
        return "fill in brief.md and change the animation in film/"
    length, wanted = film_length(project), answers.get("length")
    new_length = f", also its length from {length:g} s to {wanted} s" if wanted and length != float(wanted) else ""
    return f"complete brief.md and change the animation in film/{new_length}"


def _next_steps(project: Path, answers: brief.Answers) -> str:
    """Tell how to get from a new project to a film, starting with what this computer or folder still needs."""
    folder, path = run_folder(project), path_from_run_folder(project)
    argument = f'"{path}"' if " " in path else path
    steps = [
        f"run `reels render {argument}`",
        _change_film(project, answers),
        f"run `reels check {argument}` before the next render",
    ]
    if not doctor.check_packages().ok:
        steps.insert(0, "run `reels doctor` and install what it names, because the sample animation needs it")
    if folder != Path.cwd():
        steps.insert(0, f"open a terminal in {folder}, because reels finds this film only from there")
    return "\n".join(f"  {number}. {step}" for number, step in enumerate(steps, 1))


def _answers(args: argparse.Namespace) -> dict[str, str]:
    """Collect the brief: an option replaces an answer of the file, and only open questions are asked."""
    options = {question.name: getattr(args, question.name) for question in brief.QUESTIONS}
    given = brief.load(args.brief) if args.brief else {}
    given |= brief.check({name: answer for name, answer in options.items() if answer is not None})
    return questions.ask(given) if args.ask else given


def _init(args: argparse.Namespace) -> int:
    root: Path | None = args.projects_root
    projects = root or workspace.PROJECTS
    new_folder(projects, args.slug)
    answers = _answers(args)
    target = scaffold(projects, args.slug, args.content, answers=answers)
    if root is None:
        workspace.prepare(Path.cwd())
    console.success(f"project created: {target}")
    print(f"It already has a short sample film. Next steps:\n{_next_steps(target, answers)}")
    return 0


def _check(args: argparse.Namespace) -> int:
    problems = check_project(args.project_dir)
    motion = args.project_dir / "data" / "motion.json"
    if not problems and motion.is_file():
        name_access(load_spec(motion))
    notes = [] if problems else warnings(args.project_dir)
    for note in notes:
        console.warning(note)
    if args.beats and not problems:
        show_distances(args.project_dir)
    if args.deep and not problems:
        problems = safe_area.film_problems(args.project_dir)
    console.provide(**json_data.checked_project(args.project_dir, problems, notes))
    record_check(args.project_dir, problems)
    return console.report(problems, "configuration and margins are valid")


def _add_brief(init: argparse.ArgumentParser) -> None:
    init.add_argument("--ask", action="store_true", help="answer six short questions for brief.md")
    init.add_argument(
        "--brief", type=Path, metavar="FILE", help="JSON file with the answers, named like the options below"
    )
    for question in brief.QUESTIONS:
        if question.name != "platform":
            text = f"{question.text} Example: {question.example}"
            init.add_argument(f"--{question.name}", metavar="ANSWER", help=text)


def register(commands: Commands) -> None:
    init = commands.add_parser("init", help="create a new reel project with a sample film")
    init.add_argument("slug", help="folder name, e.g. summer-in-gdansk")
    init.add_argument("--projects-root", type=Path, help="folder with projects (default: work/projects)")
    init.add_argument("--content", choices=(AUTO, *CONTENT), default=AUTO, help="kind of film, see `reels profiles`")
    init.add_argument("--platform", choices=tuple(PLATFORMS), help="where the film will be published (default: all)")
    _add_brief(init)
    init.set_defaults(handler=_init)

    check = commands.add_parser("check", help="check the configuration and margins of a project")
    check.add_argument("project_dir", type=Path)
    check.add_argument("--deep", action="store_true", help="also look for text outside the safe area of motion.json")
    check.add_argument("--beats", action="store_true", help="show how far the scene changes are from the beats")
    check.set_defaults(handler=_check)
