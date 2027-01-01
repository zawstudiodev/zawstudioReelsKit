"""The ``describe`` command: a second version of a finished film with audio description."""

from __future__ import annotations

import argparse
import subprocess
from dataclasses import replace
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.footage import probe
from reelskit.delivery.output import replacing
from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.video_input import sound_input, video_input
from reelskit.film.spec import VOICE, load_spec
from reelskit.film.tracks import all_tracks, start_of
from reelskit.project import captions, description, voice_over
from reelskit.project.results import claim_results, finished_film
from reelskit.schema import read_object
from reelskit.sound import pauses as speech_pauses
from reelskit.sound import tts
from reelskit.sound.levels import STEPS_PER_S
from reelskit.sound.loudness import SILENCE_LUFS, TRUE_PEAK_DB, analyse
from reelskit.standards import DUCK_ATTACK_S, DUCK_DB, DUCK_RELEASE_S, TARGET_LUFS

SHORTEST_GAP_S = 0.3


def _seconds(file: Path, streams: str = "format=duration") -> str:
    command = ["ffprobe", "-v", "error", "-show_entries", streams, "-of", "csv=p=0", *sound_input(file)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ValueError(f"{file.name} is not a readable sound file")
    return result.stdout.strip()


def _spoken(recording: Path, start: float, duration: float) -> list[description.Span]:
    """Return when somebody speaks in a recording of a voice, in seconds of the film."""
    levels = speech_pauses.measure(recording, duration + start)
    limit = speech_pauses.find_limit(levels.peaks, SHORTEST_GAP_S)
    if limit is None:
        return []
    quiet = speech_pauses.find(levels, limit, SHORTEST_GAP_S, 0).spans
    edges = [0.0, *(edge for span in quiet for edge in span), len(levels.peaks) / STEPS_PER_S]
    spans = zip(edges[::2], edges[1::2], strict=True)
    return [(max(begin - start, 0), end - start) for begin, end in spans if end > max(begin, start)]


def _sounds(film: Path) -> tuple[list[tuple[Path, float, float]], bool]:
    """Return every voice of a text film and whether a clip of it has sound, which may hold speech too.

    A voice is its file, where the file is read from and when it starts in the film.
    """
    if not film.is_file():
        return [], False
    data = read_object(film)
    tracks = data.get("tracks")
    spoken = isinstance(tracks, list) and any(isinstance(item, dict) and item.get("role") == VOICE for item in tracks)
    scenes = data.get("scenes")
    clips = isinstance(scenes, list) and any(isinstance(item, dict) and item.get("clip") for item in scenes)
    if not (spoken or clips or data.get("voice")):
        return [], False
    spec = load_spec(film)
    voices = [
        (Path.cwd() / track.file, track.start_s, start_of(track, spec))
        for track in all_tracks(spec)
        if track.role == VOICE
    ]
    return voices, any(scene.clip and scene.clip.volume for scene in spec.scenes)


def _speech(project: Path, args: argparse.Namespace, duration: float) -> list[description.Span]:
    """Gather the speech of a film from every place that knows it. Without any of them nothing is guessed."""
    spans: list[description.Span] = []
    known = False
    if args.speech:
        spans += _spoken(args.speech, 0, duration)
        known = True
    voices, loud_clips = _sounds(project / "data" / "film.json")
    for file, start_s, at in voices:
        spans += [(begin + at, end + at) for begin, end in _spoken(file, start_s, duration - at)]
        known = True
    written = project / "data" / "captions.json"
    if loud_clips and not (written.is_file() or args.speech or args.no_speech):
        raise ValueError(
            "a clip of film.json has sound and there are no captions, so its speech is not known. Add captions, "
            "give a recording with --speech, or add --no-speech when nobody speaks in the clips"
        )
    if written.is_file():
        spans += [(item.start, item.end) for item in captions.load(written) if item.kind == "speech"]
        known = True
    if not known and not args.no_speech:
        raise ValueError(
            "nothing says when somebody speaks. Give the recording of the voice with --speech, "
            "or add --no-speech when nobody speaks in the film"
        )
    return spans


def _read_aloud(
    project: Path, args: argparse.Namespace, items: tuple[description.Description, ...]
) -> tuple[description.Description, ...]:
    """Let the local voice-over read every description that has no recording of its own."""
    script = project / "data" / voice_over.FILE_NAME
    written = read_object(script) if script.is_file() else {}
    language = args.language or str(written.get("language") or "en-us")
    preset = args.voice or written.get("voice")
    voice = tts.PROVIDERS[args.provider](args.voice_model, language, str(preset) if preset else None)
    folder = project / description.VOICE_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    result: list[description.Description] = []
    made: list[Path] = []
    for number, item in enumerate(items, 1):
        if item.file is None:
            file = folder / f"description-{number:02}.wav"
            tts.write_wav(file, voice.say(item.text))
            made.append(file)
            item = replace(item, file=file.relative_to(project).as_posix())
        result.append(item)
    if made:
        voice_over.mark(folder, made, voice.model)
    voice_over.forget(folder, "description-", {Path(item.file).name for item in result if item.file})
    return tuple(result)


def _volume(spans: list[description.Span]) -> str:
    """Return the filter that lowers the film while a description plays, with a short way down and up."""
    low = 10 ** (-DUCK_DB / 20)
    shape = "+".join(
        f"clip(min((t-{start - DUCK_ATTACK_S:.3f})/{DUCK_ATTACK_S},"
        f"({end + DUCK_RELEASE_S:.3f}-t)/{DUCK_RELEASE_S}),0,1)"
        for start, end in spans
    )
    return f"volume='1-{1 - low:.4f}*min({shape},1)':eval=frame"


def _mix(film: Path, placed: list[tuple[description.Description, Path, float]], duration: float, out: Path) -> None:
    has_sound = bool(_seconds(film, "stream=codec_type").count("audio"))
    level = analyse(film).integrated if has_sound else SILENCE_LUFS
    target = level if level > SILENCE_LUFS else TARGET_LUFS
    inputs = [*video_input(film)]
    base = "[0:a:0]" if has_sound else f"anullsrc=r=48000:cl=stereo,atrim=duration={duration:g},"
    spans = [(item.at, item.at + length) for item, _, length in placed]
    graph = [f"{base}aresample=48000,aformat=channel_layouts=stereo,{_volume(spans)}[film]"]
    for number, (item, file, _) in enumerate(placed, 1):
        inputs += sound_input(file)
        gain = target - analyse(file).integrated
        delay = round(item.at * 1000)
        graph.append(
            f"[{number}:a:0]aresample=48000,aformat=channel_layouts=stereo,volume={gain:.2f}dB,"
            f"adelay={delay}:all=1[d{number}]"
        )
    labels = "".join(f"[d{number}]" for number in range(1, len(placed) + 1))
    graph.append(
        f"[film]{labels}amix=inputs={len(placed) + 1}:duration=first:normalize=0,"
        f"alimiter=limit={TRUE_PEAK_DB}dB:level=false:latency=1[out]"
    )
    with replacing(out) as unfinished:
        run_ffmpeg(
            *inputs, "-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", "[out]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", unfinished,
        )  # fmt: skip


def _describe(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    film: Path = args.film or finished_film(project)
    if not film.is_file():
        raise FileNotFoundError(f"no finished film at {film}, render it first or name it with --film")
    duration = probe(film).duration
    free = description.pauses(_speech(project, args, duration), duration)
    if args.propose:
        for start, end in free:
            words = description.words_that_fit(end - start)
            print(f"{start:7.2f} s to {end:7.2f} s, about {words} words")
        console.provide(pauses=free)
        console.success(f"{len(free)} pauses for a description in {film.name}")
        return 0
    items = description.load(project)
    if args.voice_model:
        items = _read_aloud(project, args, items)
    placed: list[tuple[description.Description, Path, float]] = []
    problems = 0
    busy = 0.0
    for item in items:
        file = None if item.file is None else project / item.file
        if file is not None and not file.is_file():
            raise FileNotFoundError(f"no such recording: {file}")
        length = None if file is None else float(_seconds(file))
        wrong = description.problem(item, length, free)
        if not wrong and item.at < busy:
            wrong = f"description at {item.at:g} s starts before the one before it ends"
        if wrong:
            console.warning(wrong)
            problems += 1
        elif file is not None and length is not None:
            placed.append((item, file, length))
            busy = item.at + length
    results = claim_results(project)
    results.mkdir(parents=True, exist_ok=True)
    text = results / f"{film.stem}.described.txt"
    text.write_text(description.as_text(items), encoding="utf-8")
    print(text)
    if placed:
        out = results / f"{film.stem}.described.mp4"
        _mix(film, placed, duration, out)
        print(out)
    else:
        console.warning("no described film was made, because no description with a recording fits")
    summary = f"{len(placed)} of {len(items)} descriptions are in the film, {problems} do not fit"
    console.warning(summary) if problems else console.success(summary)
    return 1 if problems else 0


def register(commands: Commands) -> None:
    command = commands.add_parser("describe", help="make a version of a finished film with audio description")
    command.add_argument("project_dir", type=Path)
    command.add_argument("--propose", action="store_true", help="only list the pauses that have room for a description")
    command.add_argument("--film", type=Path, help="finished film (default: the one of the project in out/)")
    command.add_argument("--speech", type=Path, help="recording of the voice of the film, to find its pauses")
    command.add_argument("--no-speech", action="store_true", help="nobody speaks in the film")
    command.add_argument(
        "--voice-model",
        type=Path,
        metavar="FOLDER",
        help="read descriptions without a recording with a local speech model from this folder",
    )
    command.add_argument("--provider", choices=sorted(tts.PROVIDERS), default="kokoro", help="local speech model")
    command.add_argument("--voice", help="name of a preset voice of the model")
    command.add_argument("--language", help="language of the descriptions (default: of data/script.json, or en-us)")
    command.set_defaults(handler=_describe)
