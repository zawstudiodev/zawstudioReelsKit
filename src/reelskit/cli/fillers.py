"""`reels fillers <project>`: marks filler words and repeated takes in the cut list for a person to decide."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import console, speech
from reelskit.cli.arguments import Commands
from reelskit.delivery.cut_sources import read_recordings
from reelskit.delivery.recording import read_recording
from reelskit.delivery.runner import require_ffmpeg
from reelskit.project import captions, cut_list, cut_marks, filler_words, transcript
from reelskit.project.cut_list import Cut
from reelskit.schema import SpecError
from reelskit.sound import fillers
from reelskit.sound.speech import find_words
from reelskit.sound.speech_model import DEFAULT
from reelskit.sound.words import SpokenWord

HEADERS = ("part", "recording", "from", "to", "marked as", "text")
SEARCH_OPTIONS = ("file", "transcript", "model", "language")


def _require_fitting_options(args: argparse.Namespace) -> None:
    given = [name for name in SEARCH_OPTIONS if getattr(args, name) is not None]
    if args.remove and given:
        raise ValueError(f"--remove does not search, so --{given[0]} has no use")
    if args.transcript and args.model:
        raise ValueError("--transcript has the words already, so --model has no use")
    if not args.remove and args.language is None:
        raise ValueError("name the language of the recording, for example --language en")


def _whole(project: Path, name: str) -> tuple[Cut, ...]:
    """Return a list that has only one part, a recording from its start to its end."""
    file = cut_list.recording_of(project, name)
    if file is None:
        raise FileNotFoundError(f"no recording {name}, write its path from the project folder, like video/talk.mp4")
    if file.resolve().is_relative_to(project.resolve()):
        name = file.resolve().relative_to(project.resolve()).as_posix()
    if project / name == cut_list.clip_of(project):
        raise ValueError(f"{name} is made by `reels cut`, name the recording that it comes from")
    require_ffmpeg()
    return (Cut(name, 0, read_recording(file).duration),)


def _parts(project: Path, name: str | None) -> tuple[Cut, ...]:
    if name:
        return _whole(project, name)
    if not cut_list.path_of(project).is_file():
        raise FileNotFoundError(f"no {cut_list.path_of(project)} yet, name a recording: --file video/talk.mp4")
    return cut_list.load(project)


def _read(file: Path, cuts: Sequence[Cut]) -> dict[str, list[SpokenWord]]:
    names = sorted({cut.file for cut in cuts})
    if len(names) > 1:
        raise ValueError(f"--transcript is about one recording, but the list has {' and '.join(names)}")
    return {names[0]: transcript.load(file)}


def _warn_about_silence(heard: dict[str, list[SpokenWord]]) -> None:
    silent = [name for name, words in heard.items() if not words]
    if len(silent) == len(heard):
        raise ValueError(f"no words found in {' and '.join(silent)}, check its sound, --language and --model")
    for name in silent:
        console.warning(f"no words found in {name}, so its parts stay as they are")


def _listen(args: argparse.Namespace, cuts: Sequence[Cut], words: Sequence[str]) -> dict[str, list[SpokenWord]] | None:
    """Return the words of every recording, or None when the user does not want to download the model."""
    require_ffmpeg()
    recordings, problems = read_recordings(args.project_dir, cuts)
    if problems:
        raise SpecError(problems)
    model = args.model or DEFAULT
    if not speech.prepare(model, agreed=args.yes):
        return None
    heard: dict[str, list[SpokenWord]] = {name: [] for name in recordings}
    for name, recording in recordings.items():
        if recording.channels:
            console.show(f"Listening to {recording.file.name} on this computer. A long recording takes a while.")
            heard[name] = find_words(recording.file, model, args.language, fillers.as_text(words))
    _warn_about_silence(heard)
    return heard


def _filler_words(project: Path, language: str) -> tuple[str, ...]:
    words = filler_words.load(project, language)
    if not words:
        file = project / "data" / filler_words.FILE_NAME
        console.warning(f"no filler words for the language {language}, so only takes are marked. Add them to {file}")
    return words


def _show(cuts: Sequence[Cut]) -> list[Cut]:
    """Print the marked parts of a list and return them."""
    marked = [(number, cut) for number, cut in enumerate(cuts, start=1) if cut_marks.reason_of(cut)]
    rows, values = [], []
    for number, cut in marked:
        reason = cut_marks.reason_of(cut)
        text = cut.note.removeprefix(f"{reason}: ")
        rows.append((str(number), cut.file, captions.clock(cut.from_), captions.clock(cut.to), reason, text))
        times = {"from": round(cut.from_, 3), "to": round(cut.to, 3)}
        values.append({"part": number, "file": cut.file} | times | {"reason": reason, "text": text})
    if rows:
        console.show(console.table(HEADERS, rows))
    console.provide(marks=values)
    return [cut for _, cut in marked]


def _save(project: Path, cuts: Sequence[Cut]) -> None:
    if backup := cut_list.save(project, cuts):
        console.success(f"the cut list as it was before: {backup}")


def _count(number: int, name: str) -> str:
    return f"{number} {name}{'' if number == 1 else 's'}"


def _seconds(cuts: Sequence[Cut]) -> float:
    return sum((cut.to - cut.from_) / cut.speed for cut in cuts)


def _mark(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    cuts = _parts(project, args.file)
    words = _filler_words(project, args.language)
    heard = _read(args.transcript, cuts) if args.transcript else _listen(args, cuts, words)
    if heard is None:
        return 1
    found = cut_marks.add(cuts, heard, words)
    marked = _show(found)
    _save(project, found)
    reasons = [cut_marks.reason_of(cut) for cut in marked]
    counts = (
        _count(reasons.count(cut_marks.FILLER), "filler word"),
        _count(reasons.count(cut_marks.TAKE), "repeated take"),
    )
    console.success(f"{' and '.join(counts)} marked, {_seconds(marked):.1f} s: {cut_list.path_of(project)}")
    if marked:
        console.show(
            "Nothing is cut yet. Read the list and delete the note of a part that you want to keep. "
            f"`reels fillers {project} --remove` takes out the others."
        )
    return 0


def _remove(project: Path, *, agreed: bool) -> int:
    cuts = cut_list.load(project)
    marked = _show(cuts)
    kept = [cut for cut in cuts if not cut_marks.reason_of(cut)]
    if not marked:
        console.success(f"no part is marked in {cut_list.path_of(project)}")
        return 0
    if not kept:
        raise ValueError(
            "every part of the list is marked, so nothing would stay. Delete the note of a part to keep it"
        )
    parts = _count(len(marked), "marked part")
    question = f"Take {parts} ({_seconds(marked):.1f} s) out of the cut list? Your recordings stay as they are."
    if not agreed and not console.confirmed(question, "nothing was removed"):
        console.show("Nothing was removed, the marks stay in the list.")
        return 1
    _save(project, kept)
    console.success(f"{parts} taken out, {len(kept)} left: {cut_list.path_of(project)}")
    console.show(f"`reels cut {project}` makes the clip.")
    return 0


def _run(args: argparse.Namespace) -> int:
    _require_fitting_options(args)
    if not (args.project_dir / "data").is_dir():
        raise FileNotFoundError(f"no such project: {args.project_dir}")
    return _remove(args.project_dir, agreed=args.yes) if args.remove else _mark(args)


def register(commands: Commands) -> None:
    command = commands.add_parser("fillers", help="mark filler words and repeated takes in data/cuts.json")
    command.add_argument("project_dir", type=Path, help="project folder with the recordings or their cut list")
    command.add_argument("--file", metavar="VIDEO", help="start the cut list again with this whole recording")
    command.add_argument(
        "--transcript", type=Path, metavar="FILE", help="captions of the recording with word times, instead of a model"
    )
    language_help = "language of the recording, such as en or pl, because every language has its own filler words"
    speech.add_options(command, language_help=language_help, yes_help="answer every question with yes")
    command.add_argument("--remove", action="store_true", help="take the marked parts out of the cut list")
    command.set_defaults(handler=_run)
