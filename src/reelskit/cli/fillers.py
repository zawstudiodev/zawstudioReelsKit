"""`reels cut <project> --find-fillers`: marks filler words and repeated takes in the cut list for a person to read."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from reelskit.cli import console, pauses, speech
from reelskit.project import captions, cut_list
from reelskit.project.cut_list import Cut, Mark
from reelskit.schema import read_object
from reelskit.sound import fillers, speech_model
from reelskit.sound.speech import find_words

HEADERS = ("mark", "recording", "from", "to", "reason", "text")
LIST_NAME = "fillers.json"


def add_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("filler words and repeated takes")
    action = "mark them in the cut list; nothing is cut until you set remove to true"
    group.add_argument("--find-fillers", action="store_true", help=action)
    speech.add_options(group)


def require_fitting_options(args: argparse.Namespace) -> None:
    listening = {"--model": args.model, "--language": args.language, "--yes": args.yes or None}
    others = {
        "--remove-silence": args.remove_silence or None,
        "--out": args.out,
        "--zoom-cuts": args.zoom_cuts or None,
        "--cross-fade": args.cross_fade,
        "--threshold": args.threshold,
        "--min-pause": args.min_pause,
        "--margin": args.margin,
    }
    chosen = [name for name, value in (others if args.find_fillers else listening).items() if value is not None]
    if chosen and args.find_fillers:
        raise ValueError(f"--find-fillers only marks the cut list, it cannot be used with {' and '.join(chosen)}")
    if chosen:
        raise ValueError(f"{' and '.join(chosen)} can only be used with --find-fillers")


def _listed(project: Path, language: str | None) -> list[str]:
    path = project / "data" / LIST_NAME
    own = read_object(path) if path.is_file() else {}
    for name, entries in own.items():
        if not isinstance(entries, list) or not all(isinstance(entry, str) for entry in entries):
            raise ValueError(f'{LIST_NAME}: {name} must be a list of words, for example {{"pl": ["no"]}}')
    chosen = [language.split("-")[0]] if language else list(fillers.FILLERS)
    if unknown := [name for name in chosen if name not in fillers.FILLERS and name not in own]:
        raise ValueError(f"there is no list of filler words for {unknown[0]}, write one in data/{LIST_NAME}")
    return [word for name in chosen for word in (*fillers.FILLERS.get(name, ()), *own.get(name, ()))]


def _confirmed(mark: Mark, old: Sequence[Mark]) -> Mark:
    same = (
        o for o in old if (o.file, o.reason) == (mark.file, mark.reason) and o.from_ < mark.to and mark.from_ < o.to
    )
    return replace(mark, remove=any(o.remove for o in same))


def find(project: Path, args: argparse.Namespace) -> int:
    listed = _listed(project, args.language)
    old: tuple[Mark, ...] = ()
    cuts: tuple[Cut, ...]
    if args.file is None and cut_list.path_of(project).is_file():
        written = cut_list.read_list(project)
        cuts, old = written.cuts, written.marks
    else:
        cuts = pauses.choose_parts(project, args.file)
    model = args.model or speech_model.DEFAULT
    if not speech.prepare(model, agreed=args.yes):
        return 1
    marks: list[Mark] = []
    for name in dict.fromkeys(cut.file for cut in cuts):
        recording = cut_list.recording_of(project, name)
        if recording is None:
            raise FileNotFoundError(f"there is no recording {name}")
        parts = [cut for cut in cuts if cut.file == name]
        for one in fillers.find(find_words(recording, model, args.language), listed):
            if any(cut.from_ < one.end and one.start < cut.to for cut in parts):
                mark = Mark(name, round(one.start, 3), round(one.end, 3), one.reason, one.text)
                marks.append(_confirmed(mark, old))
    if not marks:
        console.success("no filler word and no repeated take was heard, so the cut list stays as it is")
        return 0
    rows = [
        (str(number), m.file, captions.clock(m.from_), captions.clock(m.to), m.reason, m.text)
        for number, m in enumerate(marks, start=1)
    ]
    console.show(console.table(HEADERS, rows), marks=[mark.to_dict() for mark in marks])
    if backup := cut_list.save(project, cuts, marks):
        console.success(f"copy of the old cut list saved: {backup}")
    count = "1 mark" if len(marks) == 1 else f"{len(marks)} marks"
    console.success(f"{count} saved: {cut_list.path_of(project)}")
    console.show('Nothing is cut yet. Set "remove": true for each mark that you want to lose, then run `reels cut`.')
    return 0
