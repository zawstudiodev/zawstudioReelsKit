"""``reels export``: a folder with everything that a person needs to publish the film, for every platform."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from reelskit import progress
from reelskit.cli import (
    console,
    export_files,
    export_plan,
    export_results,
    history,
    json_data,
    notify,
    params,
    render,
    stems,
    timeline_export,
)
from reelskit.cli.arguments import Commands
from reelskit.cli.export_plan import Picture, Target
from reelskit.cli.export_results import CHECKS, FILM, LOUDNESS, Result
from reelskit.cli.platform_label import concerns
from reelskit.delivery.output import replacing
from reelskit.delivery.platform_limits import codec_conflicts, film_conflicts, listed
from reelskit.delivery.post_text import post_notes
from reelskit.delivery.profiles import PLATFORMS, Platform
from reelskit.delivery.resize import resize
from reelskit.delivery.runner import require_ffmpeg
from reelskit.project import versions
from reelskit.project.config import film_length
from reelskit.project.results import results_place
from reelskit.sound.target import LoudnessTarget
from reelskit.work_folder import work_folder

RENDERED, COPIED, ENCODED = "rendered", "copied", "encoded again"
STEMS = "stems"
WHOLE_FILM = {"start": None, "end": None, "skip_loudness": False, "skip_picture_check": False}


def _whole_film(args: argparse.Namespace) -> argparse.Namespace:
    """Return the arguments with which ``reels render`` would render and check the whole film."""
    platform = args.platform and ",".join(args.platform)
    return argparse.Namespace(**vars(args) | WHOLE_FILM | {"platform": platform, "out": None})


def _several(count: int) -> str:
    places = "some texts stand in another place for some of the platforms"
    return f"Note: {places}, so {count} films are rendered."


class Export:
    """Makes the files for all platforms. A failure stays with its own platforms, and the others go on."""

    def __init__(self, args: argparse.Namespace, path: Path, found: Sequence[Target]) -> None:
        self.args = _whole_film(args)
        self.path = path
        self.length = film_length(args.project_dir)
        self.wanted_loudness: LoudnessTarget | None = None
        self.results = {target.name: Result(target) for target in found}

    def name_conflicts(self) -> None:
        """Warn before the render about everything that a platform could refuse."""
        for result in self.results.values():
            settings = result.target.settings
            conflicts = settings.platform.conflicts(settings.size)
            conflicts += film_conflicts(settings.platform, settings.ratio, self.length)
            conflicts += codec_conflicts(settings.platform, settings.quality.codec)
            result.warnings = conflicts + post_notes(self.args.project_dir, (result.target.name,))
            for conflict in result.warnings:
                console.warning(conflict)

    def _attempt(self, what: str, results: Sequence[Result], step: Callable[[], object]) -> None:
        try:
            step()
        except (RuntimeError, ValueError, OSError) as error:
            console.error(error)
            for result in results:
                result.failed.append(what)

    def make_all(self, pictures: Sequence[Picture], sources: export_files.Sources) -> None:
        if len(pictures) > 1:
            console.show(_several(len(pictures)))
        for number, picture in enumerate(pictures, 1):
            if len(pictures) > 1:
                names = listed(tuple(target.name for target in picture.targets), "and")
                console.show(f"\nFilm {number} of {len(pictures)}: for {names}")
            self._make(picture, sources)

    def _make(self, picture: Picture, sources: export_files.Sources) -> None:
        """Make the films of one picture, and then the files next to them."""
        results = [self.results[target.name] for target in picture.targets]
        with console.part() as details, console.noted_warnings() as noted:
            self._attempt(FILM, results, partial(self._render, picture, results))
            made = [result for result in results if result.facts is not None]
            if made:
                self._attempt(CHECKS, made, partial(self._check, picture, made))
        for result in results:
            result.details = details
            result.warnings += [message for message in noted if concerns(message, result.target.name)]
        with work_folder("reels-cover-") as folder:
            for result in made:
                self._save_files(result, sources, folder)

    def _render(self, picture: Picture, results: Sequence[Result]) -> None:
        """Render the first film and make the others from it."""
        first, *others = results
        saved: dict[str, Path] = {}
        names = {"stems_name": first.target.film, "saved_stems": saved}
        args = argparse.Namespace(**vars(self.args) | names)
        self.wanted_loudness = render.make_film(args, self.path, first.target.film, picture.settings)
        self._finish(first, RENDERED)
        for result in others:
            self._attempt(FILM, [result], partial(self._make_from, results, result))
            if saved and result.facts is not None:
                self._attempt(STEMS, [result], partial(self._copy_stems, saved, first.target, result.target))

    def _copy_stems(self, saved: dict[str, Path], source: Target, wanted: Target) -> None:
        """Give a platform the stems of the render. Its film without music gets the size of its film."""
        settings = wanted.settings

        def encode(film: Path, out: Path) -> None:
            resize(film, out, settings.fps, settings.size, settings.quality)

        stems.copy(saved, wanted.film, None if settings.size == source.settings.size else encode)

    def _finish(self, result: Result, made: str) -> None:
        result.made, result.facts = made, versions.measure(result.target.film, with_loudness=False)

    def _check(self, picture: Picture, made: Sequence[Result]) -> None:
        """Check once what is the same in all films of one picture."""
        progress.start("checks")
        film, wanted = made[0].target.film, self.wanted_loudness
        code, loudness = render.check_film(self.args, self.path, film, picture.settings, wanted)
        for result in made:
            result.loudness = loudness
            result.failed += [LOUDNESS] if code else []

    def _make_from(self, results: Sequence[Result], result: Result) -> None:
        """Copy a finished film of the same size, or make the largest one smaller."""
        wanted, settings = result.target, result.target.settings
        done = [other.target for other in results if other.facts is not None]
        same = next((target for target in done if target.settings.size == settings.size), None)
        if same is not None:
            with replacing(wanted.film) as unfinished:
                versions.link_or_copy(same.film, unfinished)
            self._finish(result, COPIED)
            console.success(f"copied the film of {same.name} for {wanted.name}, without a new render: {wanted.film}")
            return
        progress.start("encoding", round((self.length or 0) * settings.fps))
        resize(done[0].film, wanted.film, settings.fps, settings.size, settings.quality)
        self._finish(result, ENCODED)
        console.success(f"encoded the film of {done[0].name} again for {wanted.name}, {settings.size}: {wanted.film}")

    def _save_files(self, result: Result, sources: export_files.Sources, folder: Path) -> None:
        target, project = result.target, self.args.project_dir
        steps: dict[str, Callable[[], Path | None]] = {
            "cover": partial(export_files.save_cover, sources, target, folder),
            "captions": partial(export_files.save_captions, sources, target),
            "post text": partial(export_files.save_post_text, project, target),
        }
        with console.part(), console.noted_warnings() as noted:
            if render.report_file_size(target.film, target.settings.platform):
                result.failed.append("file size")
            for name, step in steps.items():
                self._attempt(name, [result], partial(self._save, result, name, step))
        result.warnings += noted
        console.success(f"files for {target.name}: {listed((FILM, *result.files), 'and')} in {target.folder}")

    def _save(self, result: Result, name: str, step: Callable[[], Path | None]) -> None:
        if (file := step()) is not None:
            result.files[name] = file
            console.wrote(file)


def _limits(platform: Platform) -> str:
    """Name the upload limits of a platform that its documentation gives numbers for."""
    limits = {"at least {:g} s": platform.min_s, "up to {:g} s": platform.max_s, "{} MB": platform.max_megabytes}
    return ", ".join(text.format(value) for text, value in limits.items() if value is not None) or "none stated"


def _show_plan(results: Sequence[Result], sources: export_files.Sources, project: Path, place: Path) -> None:
    """Show for every platform what an export would make, without making any of it."""
    rows, values, count = [], [], 0
    for result in results:
        target, size = result.target, result.target.settings.size
        files = {"film": target.film} | export_files.planned(project, target, sources)
        count += len(files)
        names = ", ".join(file.name for file in files.values())
        fps, limits = target.settings.fps, _limits(target.settings.platform)
        rows.append((target.name, f"{size.width} x {size.height}", str(fps), limits, names))
        values.append(
            {
                "platform": target.name,
                "folder": target.folder,
                "film": target.film,
                "cover": files.get("cover"),
                "captions": files.get("captions"),
                "post_text": files.get("post text"),
                "width": size.width,
                "height": size.height,
                "fps": fps,
                "min_s": target.settings.platform.min_s,
                "max_s": target.settings.platform.max_s,
                "max_file_size_mb": target.settings.platform.max_megabytes,
                "warnings": result.warnings,
            }
        )
    console.show("\n" + console.table(("Platform", "Size", "FPS", "Limits", "Files"), rows), exports=values)
    console.success(f"nothing was rendered, an export would make {count} files in the folders of {place}")


def _may_replace(args: argparse.Namespace, found: Sequence[Target], sources: export_files.Sources) -> bool:
    """Ask before a file in a chosen folder is replaced, because that folder can hold files of other people."""
    if args.out is None or args.yes:
        return True
    files = [file for target in found for file in export_files.replaced(args.project_dir, target, sources)]
    if not files:
        return True
    names = ", ".join(file.relative_to(args.out).as_posix() for file in files)
    if console.confirmed(f"Replace these files in {args.out}: {names}?", "nothing was written"):
        return True
    console.show("Nothing was written. Answer y or add --yes to replace the files.")
    return False


def _show_settings(found: Sequence[Target]) -> None:
    """Name equal settings only once, with all the platforms that have them."""
    names: dict[str, list[str]] = {}
    for target in found:
        names.setdefault(str(target.settings), []).append(target.name)
    lines = [f"Settings for {listed(tuple(group), 'and')}: {settings}" for settings, group in names.items()]
    values = {target.name: json_data.render_settings(target.settings) for target in found}
    console.show("\n".join(lines), settings=values)


@console.progress()
def _export(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    if args.timeline:
        return timeline_export.run(args)
    if args.yes and args.out is None:
        raise ValueError("--yes works only with --out")
    path = render.film_file(_whole_film(args))
    params.choose(args, path)
    found = export_plan.targets(args, args.out, claim=not args.dry_run)
    export_plan.require_valid(project, found, params.given(args))
    export_plan.require_writable(path, found, params.given(args))
    if not args.dry_run:
        require_ffmpeg()
    console.provide(project=project, film_file=path)
    _show_settings(found)
    for problem in found[0].settings.footage_warnings:
        console.warning(problem)
    export = Export(args, path, found)
    export.name_conflicts()
    sources = export_files.find(args, path, found)
    pictures = export_plan.pictures(path, found, params.given(args))
    place = args.out or results_place(project)
    if args.dry_run:
        if len(pictures) > 1:
            console.show(_several(len(pictures)))
        if args.stems:
            console.show("Note: --stems also saves a file for each sound of the film, they are not counted here.")
        _show_plan(list(export.results.values()), sources, project, place)
        return 0
    if not _may_replace(args, found, sources):
        return 1
    export.make_all(pictures, sources)
    results = list(export.results.values())
    export_results.show(results)
    ready = sum(result.ready for result in results)
    history.record("export_finished", project, platforms=len(results), ready=ready)
    return export_results.report(results, place)


def register(commands: Commands) -> None:
    export = commands.add_parser("export", help="make a folder with the film, cover and texts for every platform")
    export.add_argument("project_dir", type=Path)
    names = ", ".join(name for name, platform in PLATFORMS.items() if not platform.covers)
    export.add_argument(
        "--platform",
        type=export_plan.platform_list,
        metavar="LIST",
        help=f"platforms with commas between them: {names} (default: platform in reel.json)",
    )
    export.add_argument("--cover-at", type=float, metavar="SECOND", help="moment of the film for the cover")
    render.add_settings(export)
    render.add_metadata_option(export)
    export.add_argument("--keep", action="store_true", help="also save every rendered film as a version")
    params.add_options(export)
    export.add_argument("--dry-run", action="store_true", help="show the files and limits, and render nothing")
    export.add_argument("--out", type=Path, metavar="FOLDER", help="folder for the files (default: out/)")
    export.add_argument("--yes", action="store_true", help="replace files in the folder of --out without a question")
    export.add_argument("--stems", action="store_true", help=stems.HELP)
    export.add_argument(
        "--timeline", choices=("otio",), help="save the finished film as scenes and sounds for a video editor"
    )
    export.set_defaults(handler=notify.notified(_export))
