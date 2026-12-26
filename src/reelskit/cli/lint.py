from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import require_engine_file
from reelskit.motion.lint import look_at_page
from reelskit.motion.spec import MotionSpec, load_spec


def _lint(args: argparse.Namespace) -> int:
    path = require_engine_file(args.project_dir)
    if path.name != "motion.json":
        console.provide(film_file=path, files=[], libraries=[], findings=[])
        console.show(f"Note: {path.name} describes a text film, so there is no page code to check.")
        return 0
    spec, root = load_spec(path), Path.cwd()
    if not (root / spec.page).is_file():
        raise FileNotFoundError(f"motion.json: missing file {spec.page}")
    report = look_at_page(spec, root)
    console.provide(film_file=path, **report._replace(findings=[])._asdict())
    console.provide(findings=[finding._asdict() for finding in report.findings])
    if report.libraries:
        console.show(f"Note: libraries are not checked, the page loads {', '.join(report.libraries)}")
    files = f"{len(report.files)} {'file' if len(report.files) == 1 else 'files'}"
    return console.report(list(map(str, report.findings)), f"no code that gives unstable frames in {files}")


def warn(project: Path, spec: MotionSpec) -> None:
    """Say before a render that the page has such code, because the film shows a fixed date and fixed chance."""
    if count := len(look_at_page(spec, Path.cwd()).findings):
        places = "1 place" if count == 1 else f"{count} places"
        console.warning(
            f"the film page depends on the clock, on chance or on the internet in {places}, "
            f"run `reels lint {project.as_posix()}`"
        )


def register(commands: Commands) -> None:
    lint = commands.add_parser("lint", help="find code in a film page that gives unstable frames")
    lint.add_argument("project_dir", type=Path)
    lint.set_defaults(handler=_lint)
