from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path

from reelskit.cli import console, speech
from reelskit.cli.arguments import Commands
from reelskit.project import voice_over
from reelskit.sound import speech_model, tts
from reelskit.sound.speech import find_words


def _listen(args: argparse.Namespace, language: str) -> voice_over.Listen:
    code = language.partition("-")[0]
    model = args.model or speech_model.DEFAULT
    if not speech.prepare(model, agreed=args.yes):
        raise ValueError("word times need the speech model, leave out --word-times to go on without them")
    return partial(find_words, model=model, language=code)


def _voice(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    language, chosen, scenes = voice_over.load(project / "data")
    voice = tts.PROVIDERS[args.provider](args.voice_model, language, args.voice or chosen)
    listen = _listen(args, language) if args.word_times else None
    result = voice_over.make(project, voice, scenes, listen, args.replace)
    for file in result.files:
        console.wrote(file)
    console.wrote(result.captions)
    for note in result.notes:
        console.warning(note)
    tracks = [
        {"file": file.as_posix(), "role": "voice", "at": start}
        for file, start in zip(result.files, result.starts, strict=True)
    ]
    console.provide(files=result.files, captions=result.captions, tracks=tracks, notes=result.notes)
    first = f'{{"file": "{tracks[0]["file"]}", "role": "voice", "at": {tracks[0]["at"]}}}'
    console.success(
        f'{len(result.files)} voice files made with {voice.model} and marked as AI-made. Add them to "tracks" '
        f"of film.json, one for each scene: {first}"
    )
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("voice", help="read data/script.json aloud with a local speech model")
    parser.add_argument("project_dir", type=Path, help="project with data/script.json")
    parser.add_argument("--provider", choices=sorted(tts.PROVIDERS), default="kokoro", help="local speech model")
    parser.add_argument("--voice-model", type=Path, required=True, metavar="FOLDER", help="folder with the model files")
    parser.add_argument("--voice", help="name of a preset voice of the model")
    parser.add_argument("--word-times", action="store_true", help="find word times with the speech recognition model")
    parser.add_argument("--replace", action="store_true", help="make the voice files again")
    parser.add_argument("--model", help="speech recognition model for --word-times")
    parser.add_argument("--yes", action="store_true", help="download a missing recognition model without a question")
    parser.set_defaults(handler=_voice)
