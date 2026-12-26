from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console, speech
from reelskit.cli.arguments import Commands
from reelskit.delivery import settings
from reelskit.motion.render import packages_fix
from reelskit.project import captions, script, voice_over
from reelskit.project.config import caption_notes, film_length
from reelskit.project.script import Script, Slot
from reelskit.project.voice_over import Take
from reelskit.sound import speech_model, voice_model
from reelskit.sound.speech import find_words
from reelskit.sound.voice_model import MODELS, Line, VoiceModel
from reelskit.sound.voice_words import follow, letters, script_words
from reelskit.sound.words import SpokenWord

HEADERS = ("scene", "starts at", "voice", "scene length", "file")
LIST_HEADERS = ("model", "language", "voices")


def _list_models() -> int:
    rows, values = [], []
    for model in MODELS.values():
        rows += [(model.name, language, ", ".join(names)) for language, names in model.voices.items()]
        voices = {language: list(names) for language, names in model.voices.items()}
        values.append({"name": model.name, "license": model.license, "megabytes": model.megabytes, "voices": voices})
    console.show(console.table(LIST_HEADERS, rows), models=values)
    return 0


def _prepare(model: VoiceModel, *, agreed: bool) -> bool:
    """Download a missing model after a yes. The result is False when the user does not want it."""
    files = voice_model.missing_files(model)
    if not files:
        return True
    megabytes = max(1, round(sum(file.size for file in files) / 1e6))
    question = (
        f"The voice model {model.name} is not on this computer yet. Download {megabytes} MB from {model.site} "
        f"({model.license} license)? Your script stays on this computer."
    )
    if not agreed and not console.confirmed(question, "nothing was downloaded"):
        console.show("Nothing was downloaded. Answer y or add --yes to load the voice model.")
        return False
    for file in files:
        voice_model.download(model, file)
        console.success(f"{file.name} of the voice model {model.name} downloaded")
    return True


def _hear(recording: Path, line: Line) -> list[SpokenWord]:
    """Find the words of the script in a finished recording."""
    words = script_words(line.text)
    return follow(words, words, letters(find_words(recording, speech_model.DEFAULT, line.language)))


def _require_words(model: VoiceModel) -> None:
    """Stop before the long work when the captions could not be made after it."""
    if not model.has_words and (missing := speech_model.missing_packages()):
        fix = packages_fix(speech_model.EXTRA)
        raise RuntimeError(
            f"missing packages: {', '.join(missing)}. {model.name} has no word times without. Run: {fix}"
        )


def _listener(model: VoiceModel, *, agreed: bool) -> voice_over.Listener | None:
    """Return the way to find the words of a model that does not tell their times itself."""
    if model.has_words:
        return None
    if not speech_model.missing_packages() and speech.prepare(speech_model.DEFAULT, agreed=agreed):
        return _hear
    console.warning(f"{model.name} does not tell when it says a word, so {voice_over.FILE_NAME} has no word times")
    return None


def _record(recorder: voice_over.Recorder, spoken: Script, listen: voice_over.Listener | None) -> list[Take]:
    takes: list[Take] = []
    for scene in spoken.scenes:
        state = "has not changed" if recorder.is_saved(scene) else "is ready"
        takes.append(recorder.take(scene, listen))
        console.success(f"the voice of {scene.name} {state}: {takes[-1].length:g} s")
    return takes


def _show(takes: Sequence[Take], rooms: Sequence[float | None]) -> None:
    rows, values = [], []
    for take, room in zip(takes, rooms, strict=True):
        length = "-" if room is None else f"{room:g} s"
        rows.append((take.name, captions.clock(take.start), f"{take.length:g} s", length, take.file))
        values.append(asdict(take) | {"scene_length": room})
    console.show(console.table(HEADERS, rows), scenes=values)


def _advise(takes: Sequence[Take], slots: Sequence[Slot], spoken: Script, film_s: float | None) -> None:
    for item in voice_over.overruns(takes, slots, spoken, film_s):
        console.warning(
            f"the voice of {item.name} takes {item.length:g} s and its scene {item.room:g} s: take out about "
            f"{item.extra_words} of {item.words} words, or let the scene end at {item.end:g} s"
        )
    for name, seconds in voice_over.late(takes, slots):
        console.warning(f"the voice of {name} starts {seconds:g} s late, because the voice before it still speaks")


def _point_out(project: Path, track: Path) -> None:
    """Say how the film gets the voice, unless its settings or its score name the file already."""
    engine = settings.engine_file(project)
    score = settings.read_json(engine).get("score") if engine else None
    files = [path for path in (engine, Path(score) if isinstance(score, str) else None) if path and path.is_file()]
    if any(track.name in path.read_text(encoding="utf-8", errors="replace") for path in files):
        return
    if engine is None or engine.name == "film.json":
        console.show(
            f'The film does not play the voice yet, add to film.json: "voice": {{"file": "{track.as_posix()}"}}'
        )
    else:
        console.show(f"The film does not play the voice yet, load {track.as_posix()} with for_score() in its score")


def _save_captions(project: Path, takes: Sequence[Take], film_s: float | None) -> int:
    target, items = project / "data" / captions.FILE_NAME, voice_over.captions(takes, film_s)
    for note in caption_notes(project, items):
        console.warning(note)
    if backup := captions.save(target, items):
        console.success(f"copy of the old captions saved: {backup}")
    console.success(f"{len(items)} captions with the words of the script saved: {target}")
    problems = captions.timing_problems(items, film_s)
    for problem in problems:
        console.failure(problem)
    return 1 if problems else 0


def _speak(project: Path, *, with_captions: bool, agreed: bool) -> int:
    if not (project / "data").is_dir():
        raise FileNotFoundError(f"no such project: {project}")
    spoken = script.load(project)
    slots, model = script.slots(project, spoken), MODELS[spoken.model]
    voice_model.require_packages(model)
    voice_over.require_own_files(project, spoken)
    if with_captions:
        _require_words(model)
    recorder = voice_over.Recorder(project, spoken)
    if not all(map(recorder.is_saved, spoken.scenes)) and not _prepare(model, agreed=agreed):
        return 1
    takes = voice_over.placed(_record(recorder, spoken, _listener(model, agreed=agreed)), slots)
    track, film_s = voice_over.save(project, spoken, takes), film_length(project)
    _show(takes, voice_over.rooms(takes, slots, film_s))
    _advise(takes, slots, spoken, film_s)
    console.success(f"voice of the whole film saved: {track}")
    _point_out(project, track)
    return _save_captions(project, takes, film_s) if with_captions else 0


def _voice(args: argparse.Namespace) -> int:
    if args.list:
        return _list_models()
    if args.project_dir is None:
        raise ValueError("name the project folder with data/script.json, or add --list to see the voices")
    return _speak(args.project_dir, with_captions=args.captions, agreed=args.yes)


def register(commands: Commands) -> None:
    voice = commands.add_parser("voice", help="read the script in data/script.json aloud with a local speech model")
    voice.add_argument("project_dir", type=Path, nargs="?", help="project folder with data/script.json")
    voice.add_argument("--list", action="store_true", help="show the models with their languages and voices")
    voice.add_argument(
        "--captions",
        action="store_true",
        help="also write the words to data/captions.json and keep a copy of older ones",
    )
    voice.add_argument("--yes", action="store_true", help="download a missing model without a question")
    voice.set_defaults(handler=_voice)
