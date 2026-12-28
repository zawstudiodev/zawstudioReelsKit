from __future__ import annotations

import argparse
import csv
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from reelskit.cli import batch_plan, console, export_plan, notify, render
from reelskit.cli.arguments import Commands
from reelskit.cli.batch_plan import PlannedFilm, Source
from reelskit.cli.platform_label import labelled
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import PLATFORMS
from reelskit.delivery.runner import require_ffmpeg
from reelskit.film import spec as film
from reelskit.film.providers import require_provider
from reelskit.project import film_table, finished_films
from reelskit.project.film_table import NAME_COLUMN, Table
from reelskit.project.finished_films import Finished
from reelskit.project.params import NOTHING, Chosen
from reelskit.project.results import claim_results
from reelskit.project.versions import measure
from reelskit.schema import SpecError
from reelskit.standards import MAX_UNCONFIRMED_FILMS

RESULTS_FILE = "results.csv"
NOT_RENDERED = "not rendered"
OLD_FILM = "the file is an older film"
REASON_LENGTH = 100
_ROWS = re.compile(r"(\d+)(?:-(\d+))?")
WHOLE_FILM = {
    **{"start": None, "end": None, "keep": False, "skip_loudness": False, "skip_picture_check": False},
    **{"values": None, "params": None, "chosen": Chosen()},
}


def _row_list(text: str) -> tuple[range, ...]:
    """Argument type for ``--rows``: numbers and ranges with commas between them, such as ``2,5-8``."""
    found = []
    for part in text.split(","):
        match = _ROWS.fullmatch(part.strip())
        first, last = (int(match[1]), int(match[2] or match[1])) if match else (1, 0)
        if first > last:
            raise argparse.ArgumentTypeError(f"must be row numbers such as 2,5-8, not '{text}'")
        found.append(range(first, last + 1))
    return tuple(found)


def _chosen_rows(table: Table, films: Sequence[PlannedFilm], wanted: Sequence[range] | None) -> set[int]:
    """Return the numbers of the rows to render. Every part of ``--rows`` has to name a row of the table."""
    numbers = {planned.row for planned in films}
    if wanted is None:
        return numbers
    if empty := [part for part in wanted if not any(number in part for number in numbers)]:
        named = ", ".join(str(part[0]) if part[0] == part[-1] else f"{part[0]}-{part[-1]}" for part in empty)
        raise SpecError([f"--rows: {table.path.name} has no film in row {named}"])
    return {number for number in numbers if any(number in part for part in wanted)}


@dataclass(slots=True)
class Job:
    """What became of one film. ``film`` is None until the film exists as its row wants it."""

    planned: PlannedFilm
    film: Finished | None = None
    state: str = NOT_RENDERED
    details: Mapping[str, object] = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return self.film is not None and self.film.passed

    @property
    def length_s(self) -> float | None:
        return self.film.length_s if self.film else None

    @property
    def result(self) -> str:
        """Tell what happened. The film of an earlier run stays, so nobody may take it for the new one."""
        is_old = self.film is None and self.planned.out.is_file()
        return f"{self.state} ({OLD_FILM})" if is_old else self.state

    def finish(self, how: str, film: Finished) -> None:
        self.film = film
        self.state = how if film.passed else f"{how}, but a check failed"

    def fail(self, error: Exception) -> None:
        """Keep the start of the message. The whole one can have many lines, and it was already printed."""
        reason = str(error).partition("\n")[0]
        self.state = f"failed: {reason[:REASON_LENGTH]}{'...' if len(reason) > REASON_LENGTH else ''}"


def _values(job: Job, platform: str | None) -> dict[str, object]:
    """Return what ``--json`` tells about one film."""
    named = {} if platform is None else {"platform": platform}
    return named | {
        "row": job.planned.row,
        "film": job.planned.out,
        "params": job.planned.values,
        "length_s": job.length_s,
        "ready": job.ready,
        "result": job.result,
        "details": job.details,
    }


def _save(jobs: Sequence[Job], table: Table, file: Path) -> None:
    """Save the results for the program that saved the table, with its separator and its way to write numbers."""
    with replacing(file) as unfinished, unfinished.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=table.separator)
        writer.writerow(("row", "file", "length_s", "result"))
        for job in jobs:
            length = "" if job.length_s is None else table.decimal(job.length_s)
            writer.writerow((job.planned.row, job.planned.out.name, length, job.result))


def _is_wanted(count: int, skip_question: bool) -> bool:
    """Ask before many films, because they can take hours."""
    if count <= MAX_UNCONFIRMED_FILMS or skip_question:
        return True
    if console.confirmed(f"Render {count} films? This can take hours.", "nothing was rendered"):
        return True
    console.show("Nothing was rendered.")
    return False


class Batch:
    """Renders the films of a table one after another and remembers the finished ones."""

    def __init__(self, source: Source, table: Table, films: Sequence[PlannedFilm], rows: set[int]) -> None:
        self.source = source
        self.table = table
        self.folder = source.folder
        finished_films.refuse_other_table(self.folder, table.path)
        self.record = finished_films.load(self.folder)
        self.jobs = [Job(planned) for planned in films]
        self.chosen = [job for job in self.jobs if job.planned.row in rows]

    def find_finished(self) -> list[Job]:
        """Mark the films that would not change, and return the others of the chosen rows."""
        files = self.source.files()
        for job in self.jobs:
            out = job.planned.out
            film = self.record.get(out.name)
            if film and finished_films.is_current(out, film, self.source.made_from(job.planned, files)):
                job.finish("not changed", film)
        return [job for job in self.chosen if job.film is None]

    def _render(self, job: Job) -> Finished:
        """Render a film. Its sources are read before, so a change during the render makes it outdated."""
        planned = job.planned
        sources = self.source.made_from(planned, self.source.files())
        choices = vars(self.source.args) | WHOLE_FILM | {"out": planned.out, "given": planned.given}
        with console.part() as job.details:
            code = render.run(argparse.Namespace(**choices))
        facts = measure(planned.out, with_loudness=False)
        return Finished(sources, facts.sha256, facts.length_s, passed=code == 0)

    def save_results(self) -> None:
        file = self.folder / RESULTS_FILE
        try:
            _save(self.jobs, self.table, file)
            console.success(f"saved the results: {file}")
        except OSError as error:
            console.warning(f"the results were not saved: {error}")

    def prepare(self) -> None:
        """Save the results before the first render, so a file that cannot be replaced is known at once.

        Another table can take the folder while the question waits for an answer, so the owner is checked again.
        """
        claim_results(self.source.args.project_dir)
        finished_films.refuse_other_table(self.folder, self.table.path)
        _save(self.jobs, self.table, self.folder / RESULTS_FILE)
        finished_films.save(self.folder, self.table.path, self.record)

    def render(self, job: Job) -> None:
        """Render a film and keep the result. A failure never stops the films after it."""
        try:
            film = self.record[job.planned.out.name] = self._render(job)
            finished_films.save(self.folder, self.table.path, self.record)
            job.finish("rendered", film)
        except (RuntimeError, ValueError, OSError) as error:
            console.error(error)
            job.fail(error)


def _show(batches: Sequence[Batch]) -> None:
    jobs = [(batch.source.platform, job) for batch in batches for job in batch.chosen]
    named = batches[0].source.platform is not None
    headers = ("Row", *(("Platform",) if named else ()), "File", "Length", "Result")
    rows = [
        (
            str(job.planned.row),
            *((platform,) if platform else ()),
            job.planned.out.name,
            "" if job.length_s is None else f"{job.length_s:.1f} s",
            job.result,
        )
        for platform, job in jobs
    ]
    table = console.table(headers, rows)
    console.show(f"\n{table}", films=[_values(job, platform) for platform, job in jobs])


def _run(batches: Sequence[Batch], waiting: Sequence[tuple[Batch, Job]]) -> None:
    """Render the films of all platforms, and save the results also when somebody stops the command."""
    for batch in batches:
        batch.prepare()
    try:
        for number, (batch, job) in enumerate(waiting, 1):
            platform = f", {batch.source.platform}" if batch.source.platform else ""
            console.show(f"\nFilm {number} of {len(waiting)}: row {job.planned.row}{platform}, {job.planned.out.name}")
            batch.render(job)
    finally:
        _show(batches)
        for batch in batches:
            batch.save_results()


def _report(batches: Sequence[Batch], folder: Path) -> int:
    jobs = [job for batch in batches for job in batch.chosen]
    others = [str(row) for row in dict.fromkeys(sorted(job.planned.row for job in jobs if not job.ready))]
    ready = sum(job.ready for job in jobs)
    text = f"{ready} of {len(jobs)} films are ready in {folder}"
    if others:
        console.failure(f"{text}, look at row {', '.join(others)}")
        return 1
    console.success(text)
    return 0


def _plan(args: argparse.Namespace, table: Table) -> list[Batch]:
    """Check every row for every platform, so that all problems are known before the first render.

    ``--rows`` picks the same rows of the table for every platform, after the whole table was checked.
    """
    sources = [batch_plan.load(args, name) for name in args.platform or (None,)]
    planned: list[tuple[Source, list[PlannedFilm]]] = []
    found: dict[str, list[str]] = {}
    for source in sources:
        try:
            planned.append((source, batch_plan.plan(source, table)))
        except SpecError as error:
            found[source.platform or ""] = error.problems
    if found:
        problems = {name: found.get(name, []) for name in (source.platform or "" for source in sources)}
        raise SpecError(labelled(problems))
    return [Batch(source, table, films, _chosen_rows(table, films, args.rows)) for source, films in planned]


def _require_programs(source: Source) -> None:
    spec = source.spec(NOTHING)
    if isinstance(spec, film.FilmSpec):
        require_provider(spec.provider)
    require_ffmpeg()


def _batch(args: argparse.Namespace) -> int:
    if not args.table.is_file():
        raise FileNotFoundError(f"the file does not exist: {args.table}")
    table = film_table.read(args.table)
    try:
        batches = _plan(args, table)
    except SpecError as error:
        console.report(error.problems, "")
        return 2
    waiting = [(batch, job) for batch in batches for job in batch.find_finished()]
    count = sum(len(batch.chosen) for batch in batches)
    console.show(f"{args.table.name}: {count - len(waiting)} of {count} films are finished and did not change")
    if waiting:
        for batch in batches:
            _require_programs(batch.source)
    if not _is_wanted(len(waiting), args.yes):
        return 0
    _run(batches, waiting)
    return _report(batches, batch_plan.folder(args))


def register(commands: Commands) -> None:
    batch = commands.add_parser("batch", help="render one film for each row of a CSV file")
    batch.add_argument("project_dir", type=Path)
    batch.add_argument("table", type=Path, help="CSV file, its columns have the names of the film parameters")
    batch.add_argument("--name", metavar="COLUMN", help=f"column with the names of the films (default: {NAME_COLUMN})")
    batch.add_argument("--rows", type=_row_list, metavar="LIST", help="only these rows of the table, such as 2,5-8")
    render.add_settings(batch)
    render.add_metadata_option(batch)
    names = ", ".join(name for name, platform in PLATFORMS.items() if not platform.covers)
    batch.add_argument(
        "--platform",
        type=export_plan.platform_list,
        metavar="LIST",
        help=f"make each film for these platforms, in a folder for each: {names}",
    )
    batch.add_argument("--yes", action="store_true", help=f"render more than {MAX_UNCONFIRMED_FILMS} films at once")
    batch.set_defaults(handler=notify.notified(_batch))
