from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import caption_edit, caption_keywords, checks, console
from reelskit.film import spec as film
from reelskit.motion import spec as motion
from reelskit.project import sound_captions
from reelskit.project.captions import clock
from reelskit.project.timeline import read_timeline

HEADERS = ("time", "text", "reason")


def requested(args: argparse.Namespace) -> bool:
    return bool(args.suggest_sounds)


def _refuse_wrong_options(args: argparse.Namespace) -> None:
    others = args.file is not None or args.replace
    if others or caption_edit.requested(args) or caption_keywords.requested(args):
        raise ValueError("--suggest-sounds works alone: it reads the saved captions and the sound of the film")


def _load(path: Path) -> tuple[motion.MotionSpec | film.FilmSpec, bool]:
    """Return the film and whether its sound is music. The sound of a clip or a voice alone can be anything."""
    if path.name == "motion.json":
        return motion.load_spec(path), True
    spec = film.load_spec(path)
    if spec.composition is None and not spec.has_own_sound:
        raise ValueError("film.json: no sound of its own, only the plain tone of a text film, nothing to describe")
    return spec, spec.audio is not None or spec.music is not None


def _values(found: sound_captions.Proposal) -> dict[str, object]:
    """Return an entry for ``captions.json``, with its reason."""
    caption = found.caption
    entry = {"start": caption.start, "end": caption.end, "text": caption.text, "kind": caption.kind}
    return entry | {"reason": found.reason}


def run(args: argparse.Namespace) -> int:
    """Show the sounds that no caption describes. A person has to listen, so nothing is saved."""
    _refuse_wrong_options(args)
    path = checks.require_engine_file(args.project_dir)
    spec, plays_music = _load(path)
    checks.require_renderable(spec)
    timeline = read_timeline(args.project_dir, path, spec)
    known = timeline.texts.get("captions", [])
    found = sound_captions.propose(timeline.levels, timeline.hits, timeline.duration, known, plays_music=plays_music)
    sounds = list(map(_values, found))
    console.show(f"Sound: {timeline.sound_source}", sound_source=timeline.sound_source, sounds=sounds)
    if not found:
        return console.report([], "no sound without a caption was found")
    rows = [(f"{clock(c.start)} to {clock(c.end)}", c.text, item.reason) for item in found for c in [item.caption]]
    console.show(console.table(HEADERS, rows), sounds=sounds)
    count = "1 sound" if len(found) == 1 else f"{len(found)} sounds"
    advice = "listen and describe what you hear, such as [tense piano music] or [door slams]"
    return console.report([], f"{count} without a caption, nothing was saved: {advice}")


def add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--suggest-sounds", action="store_true", help="show where the film has sounds that no caption describes"
    )
