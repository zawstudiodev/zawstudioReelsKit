from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

from reelskit.delivery import cut_freshness, cut_sources, metadata, settings
from reelskit.delivery.picture_check import Part
from reelskit.delivery.platform_limits import codec_conflicts, film_conflicts
from reelskit.delivery.post_text import post_notes
from reelskit.delivery.profiles import AUTO, CODECS, Platform, Ratio
from reelskit.film import animation
from reelskit.film import spec as film
from reelskit.film.captions import covered_captions
from reelskit.film.clips import clip_notes
from reelskit.film.enlargement import enlargement_notes
from reelskit.film.providers import get_provider
from reelskit.film.track_checks import track_notes
from reelskit.film.validation import contrast_notes, font_notes, overlapping_texts, reading_notes, validate_film
from reelskit.motion import map_tiles
from reelskit.motion import spec as motion
from reelskit.motion.page import font_files
from reelskit.project import (
    ai_label,
    caption_marks,
    captions,
    cut_list,
    mask,
    params,
    readability,
    sound_captions,
    speakers,
    theme,
)
from reelskit.project.assets import has_license
from reelskit.project.captions import speed_for
from reelskit.project.margins import Element, covered, violations
from reelskit.project.page_lint import page_findings
from reelskit.schema import OBSOLETE, SpecError, build, read_object
from reelskit.standards import (
    FRAME_RATES,
    MAX_DURATION_S,
    MIN_DURATION_S,
    MIN_READING_S,
    TARGET_LENGTH_TOLERANCE_S,
    TARGET_LUFS,
)

LENGTH_FIELDS = {"reel.json": "duration_s", "motion.json": "duration", "film.json": "duration_s"}
PAGE_LENGTH = "the film page (duration in createFilm)"


@dataclass(frozen=True, slots=True)
class ReelConfig:
    """Every field of ``reel.json``. ``validate_config`` checks the values of the fields typed ``object``.

    No command reads ``lines``, a note with the texts of the film, or ``loudness_lufs``. Older versions wrote the second
    one into every project without using it, so the loudness target has the new name ``target_lufs``.
    """

    slug: str
    format: object
    resolution: object
    fps: object
    duration_s: object
    elements: tuple[Element, ...]
    content: object = AUTO
    platform: object = "all"
    quality: object = "standard"
    codec: object = "h264"
    keep_versions: bool = False
    loop: object = False
    ai_label: object = None
    target_lufs: object = None
    target_seconds: object = None
    lines: tuple[str, ...] = ()
    allowed_parts: tuple[Part, ...] = ()
    loudness_lufs: float = field(default=TARGET_LUFS, metadata={OBSOLETE: True})
    title: str = ""
    author: str = ""
    description: str = ""
    language: str = ""
    date: str = ""


def default_config(slug: str, content: str = AUTO, platform: str = "all") -> dict[str, Any]:
    return {
        "slug": slug,
        "format": "9:16",
        "content": content,
        "platform": platform,
        "resolution": AUTO,
        "fps": AUTO,
        "duration_s": 30,
        "elements": [],
        "lines": [],
    }


def validate_config(config: dict[str, Any]) -> list[str]:
    """Return every wrong field at once: unknown and missing names, wrong types and wrong values."""
    errors = settings.problems(config)
    duration = config.get("duration_s", MIN_DURATION_S)
    if not isinstance(duration, (int, float)) or not MIN_DURATION_S <= duration <= MAX_DURATION_S:
        errors.append(f"duration_s must be a number from {MIN_DURATION_S} to {MAX_DURATION_S}")
    target = config.get("target_seconds")
    if target is not None and not (isinstance(target, (int, float)) and MIN_DURATION_S <= target <= MAX_DURATION_S):
        errors.append(f"target_seconds must be a number from {MIN_DURATION_S} to {MAX_DURATION_S}")
    errors += metadata.field_problems(config)
    errors += ai_label.field_problems(config)
    errors = [f"reel.json: {error}" for error in errors]
    try:
        build(ReelConfig, config, "reel.json")
    except SpecError as error:
        return error.problems + errors
    return errors


def margin_problems(config: dict[str, Any]) -> list[str]:
    elements, ratio = build(ReelConfig, config, "reel.json").elements, settings.own_ratio(config)
    platform = settings.target_platform(config)
    return violations(elements, ratio=ratio, platform=platform) + covered(elements, platform, ratio)


def _motion_problems(path: Path, ratio: Ratio, _: str | None, given: params.Given) -> list[str]:
    return motion.problems(motion.load_spec(path, ratio, given), Path.cwd())


def _target_platform(project_dir: Path, chosen: str | None = None) -> Platform | None:
    """Return the chosen platform or the one of the project. Wrong settings in ``reel.json`` have their own message."""
    config = settings.read_json(project_dir / "data" / "reel.json") | ({"platform": chosen} if chosen else {})
    return None if settings.problems(config) else settings.target_platform(config)


def _film_problems(path: Path, ratio: Ratio, chosen: str | None, given: params.Given) -> list[str]:
    platform = _target_platform(path.parents[1], chosen)
    spec = film.load_spec(path, ratio, given, platform=platform)
    problems = validate_film(spec, Path.cwd(), platform)
    problems += covered_captions(spec, Path.cwd(), platform) if platform else []
    try:
        get_provider(spec.provider)
    except ValueError as error:
        problems.append(str(error))
    return [f"film.json: {problem}" for problem in problems]


ENGINES = {"motion.json": _motion_problems, "film.json": _film_problems}


def _written_length(path: Path) -> float | None:
    value = settings.read_json(path).get(LENGTH_FIELDS[path.name])
    return float(value) if isinstance(value, (int, float)) else None


def film_length(project_dir: Path) -> float | None:
    """Return the length of the film that a render would make, or the planned length."""
    return _written_length(settings.engine_file(project_dir) or project_dir / "data" / "reel.json")


def length_notes(project_dir: Path, fps: int, page: float | None = None) -> list[str]:
    """Name every place that holds the film length when two of them differ by more than one frame.

    ``page`` is the length set by the page of an animated film. Only a browser can read it, so a check has none.
    """
    engine = settings.engine_file(project_dir)
    if engine is None:
        return []
    files = (engine.with_name("reel.json"), engine)
    found = {f"{path.name} ({LENGTH_FIELDS[path.name]})": _written_length(path) for path in files} | {PAGE_LENGTH: page}
    lengths = {place: length for place, length in found.items() if length is not None}
    difference = max(lengths.values(), default=0) - min(lengths.values(), default=0)
    if round(difference * fps, 6) <= 1:
        return []
    places = ", ".join(f"{length:g} s in {place}" for place, length in lengths.items())
    return [f"different film lengths: {places}. The render uses {engine.name}, set the same length everywhere"]


def target_notes(project_dir: Path) -> list[str]:
    """Name a film length that is too far from ``target_seconds`` in ``reel.json``, shorter or longer."""
    target = settings.read_json(project_dir / "data" / "reel.json").get("target_seconds")
    length = film_length(project_dir)
    if not isinstance(target, (int, float)) or length is None:
        return []
    if round(abs(length - target), 6) <= TARGET_LENGTH_TOLERANCE_S:
        return []
    side = "longer" if length > target else "shorter"
    return [
        f"the film lasts {length:g} s, {side} than target_seconds in reel.json ({target:g} s) "
        f"by more than {TARGET_LENGTH_TOLERANCE_S:g} s"
    ]


def _written_fps(project_dir: Path) -> int:
    """Return the frame rate set in the files. ``auto`` counts as the lowest rate, whose frame is the longest."""
    paths = (settings.engine_file(project_dir), project_dir / "data" / "reel.json")
    choices = (settings.read_json(path).get("fps", AUTO) for path in paths if path is not None)
    return next((int(fps) for fps in choices if fps != AUTO), min(FRAME_RATES))


def _captions_problems(path: Path, _: Ratio, _platform: str | None) -> list[str]:
    items = captions.load(path)
    found = captions.text_problems(items) + captions.timing_problems(items, film_length(path.parents[1]))
    return [f"{path.name}: {problem}" for problem in found]


def _cut_list_problems(path: Path, _: Ratio, _platform: str | None) -> list[str]:
    """Check only the list itself, because a film with the finished clip does not need the recordings."""
    cut_list.load(path.parents[1])
    return []


def _values_for(path: Path, given: params.Given) -> params.Given:
    """Give the values only to the film that is rendered. Another film in the project keeps its defaults."""
    return given if path == settings.engine_file(path.parents[1]) else params.NOTHING


def _engine_problems(data: Path, ratio: Ratio, given: params.Given, platform: str | None) -> list[str]:
    """Check each engine, the captions and the cut list. A text film already reports the captions that it shows."""
    problems: list[str] = []
    finders = {name: partial(find, given=_values_for(data / name, given)) for name, find in ENGINES.items()}
    others = {captions.FILE_NAME: _captions_problems, cut_list.FILE_NAME: _cut_list_problems}
    for name, find in (finders | others).items():
        if (data / name).is_file():
            try:
                found = find(data / name, ratio, platform)
            except SpecError as error:
                found = error.problems
            problems += [problem for problem in found if not any(problem in earlier for earlier in problems)]
    return problems


def caption_notes(project_dir: Path, items: list[captions.Caption]) -> list[str]:
    """Return captions that are too short to read, and characters that the fonts of the film do not have."""
    root, path = Path.cwd(), settings.engine_file(project_dir)
    spec = settings.read_json(path) if path else {}
    style = spec.get("captions")
    own = style.get("font") if isinstance(style, dict) else None
    named = {"page": spec.get("page", ""), "font": own or spec.get("font", "")}
    page, font = map(str, theme.apply(named, root).values())
    files = font_files(page, root) if page else [font] if (root / font).is_file() else []
    files += theme.font_files(root) if page and files else []
    pictures = caption_marks.system_emoji([item.text for item in items]) if page else []
    return captions.reading_problems(items) + captions.font_problems(items, root, files) + pictures


def _speaker_notes(texts: Path, items: list[captions.Caption], background: str | None) -> list[str]:
    written = captions.load_file(texts).speakers if texts.is_file() else {}
    solid = background if background and re.fullmatch(r"#[0-9A-Fa-f]{6}", background) else None
    return speakers.speaker_notes(items, written, solid)


def _silent_notes(project_dir: Path, spec: film.FilmSpec | None, texts: Path) -> list[str]:
    """Warn when a film has a sound and shows no captions, so viewers without sound miss it."""
    engine = project_dir / "data" / "motion.json"
    advice = "add them with `reels captions`, --suggest-sounds lists the sounds"
    if spec is not None and spec.composition is not None:
        shown, sounds = texts.is_file(), sound_captions.composition_has_sound(Path.cwd() / spec.composition)
        advice = "show them in the composition and keep their text in data/captions.json"
    elif spec is not None:
        shown, sounds = spec.captions is not None, sound_captions.has_sound(spec)
    else:
        data = settings.read_json(engine) if engine.is_file() else {}
        page = data.get("page")
        cues = isinstance(page, str) and sound_captions.page_calls_cue(Path.cwd() / page)
        shown, sounds = texts.is_file(), bool(data.get("score")) or cues
    if shown or not sounds:
        return []
    return [f"the film has sound but no captions, {advice}"]


def _film_file_notes(project_dir: Path) -> list[str]:
    found = [name for name in ENGINES if (project_dir / "data" / name).is_file()]
    if not found:
        return ["no film to render yet: data/ needs motion.json for an animation or film.json for a text film"]
    if len(found) > 1:
        return ["motion.json is rendered and film.json is not: delete data/motion.json to render film.json"]
    return []


def _source_notes(project_dir: Path, spec: film.FilmSpec) -> list[str]:
    size = settings.planned_size(settings.read_json(project_dir / "data" / "reel.json"), spec.ratio)
    return enlargement_notes(spec, Path.cwd(), size)


def _readability_notes(spec: film.FilmSpec) -> list[str]:
    """Check the size and reading time of the scene texts, and the size of the captions, which have their own times.

    A text counts while all of it is on screen. Each text gets one message about its time, the one that asks for more.
    """
    blocks = {name: block for name, block in spec.blocks.items() if not block.fine_print}
    speed = speed_for([block.text for block in blocks.values()])
    short = {note.partition(": ")[0]: note for note in reading_notes(spec)}
    texts = []
    for name, block in blocks.items():
        whole = block.end - block.start - animation.enter_length(block) - animation.exit_length(block)
        shown: float | None = max(whole, 0.0)
        if name in short:
            if len(" ".join(block.text.split())) / speed <= MIN_READING_S:
                shown = None
            else:
                del short[name]
        texts.append(readability.ShownText(name, block.text, block.size, shown))
    if spec.captions:
        texts.append(readability.ShownText("captions", "", spec.captions.size, None))
    return readability.problems(texts, spec.size) + list(short.values())


def _film_notes(spec: film.FilmSpec) -> list[str]:
    root = Path.cwd()
    notes = font_notes(spec, root) + clip_notes(spec, root) + track_notes(spec, root) + overlapping_texts(spec, root)
    notes += contrast_notes(spec, root)
    scan = "run `reels assets scan` and fill in its license"
    files = dict.fromkeys(path for file in spec.recordings for path in cut_list.sources(Path(file)))
    unlicensed = [path.as_posix() for path in files if not has_license(root, path)]
    advice = {file: scan if Path(file).exists() else f"put it back, {scan}" for file in unlicensed}
    notes += _readability_notes(spec)
    if spec.mask:
        notes += mask.notes(spec.mask)
    return notes + [f"{file} has no license in an asset manifest, {steps}" for file, steps in advice.items()]


def _unused_loudness(project_dir: Path) -> list[str]:
    """Name a changed number in the old field, because its author expects it to work."""
    config = settings.read_json(project_dir / "data" / "reel.json")
    lufs = config.get("loudness_lufs", TARGET_LUFS)
    if lufs == TARGET_LUFS or config.get("target_lufs") is not None:
        return []
    return [f'reel.json: loudness_lufs has no effect, write "target_lufs": {lufs:g} instead of it']


def _platform_notes(project_dir: Path, ratio: Ratio | None) -> list[str]:
    platform = _target_platform(project_dir)
    if platform is None:
        return []
    shape = ratio or settings.own_ratio(settings.read_json(project_dir / "data" / "reel.json"))
    names = platform.covers or (platform.name,)
    codec = str(settings.read_json(project_dir / "data" / "reel.json").get("codec", CODECS[0]))
    formats = codec_conflicts(platform, codec)
    texts = post_notes(project_dir, names)
    return film_conflicts(platform, shape, film_length(project_dir)) + formats + texts


def warnings(project_dir: Path, ratio: Ratio | None = None, given: params.Given = params.NOTHING) -> list[str]:
    """Return what a person should look at in a project without problems. It does not stop a render."""
    texts, path = (project_dir / "data" / name for name in (captions.FILE_NAME, "film.json"))
    spec = film.load_spec(path, ratio, _values_for(path, given)) if path.is_file() else None
    if spec and spec.captions:
        texts = Path(spec.captions.file)
    items = captions.load(texts) if texts.is_file() else []
    notes = [f"{texts.name}: {note}" for note in caption_notes(project_dir, items)]
    background = spec.background if spec and spec.captions and isinstance(spec.background, str) else None
    notes += [f"{texts.name}: {note}" for note in _speaker_notes(texts, items, background)]
    notes += _silent_notes(project_dir, spec, texts)
    notes += cut_sources.notes(project_dir) + cut_freshness.notes(project_dir)
    notes += _unused_loudness(project_dir) + _film_file_notes(project_dir) + theme.notes(project_dir, Path.cwd())
    notes += page_findings(project_dir) or []
    notes += ai_label.notes(project_dir, Path.cwd())
    if spec:
        notes += [f"film.json: {note}" for note in _film_notes(spec) + _source_notes(project_dir, spec)]
    notes += map_tiles.notes(project_dir / "data" / "motion.json", Path.cwd())
    return (
        notes
        + length_notes(project_dir, _written_fps(project_dir))
        + target_notes(project_dir)
        + _platform_notes(project_dir, ratio)
    )


def _mask_problems(data: Path) -> list[str]:
    """A mask that a film cannot follow must stop the render, or a hidden word would be shown."""
    if not (data / mask.FILE_NAME).is_file():
        return []
    film_file = data / "film.json"
    if (data / "motion.json").is_file() or (film_file.is_file() and read_object(film_file).get("composition")):
        return ["mask.json works only with a text film (film.json without a composition): no word would be masked"]
    try:
        mask.load(data)
    except SpecError as error:
        return error.problems
    return []


def check_project(
    project_dir: Path, ratio: Ratio | None = None, given: params.Given = params.NOTHING, *, platform: str | None = None
) -> list[str]:
    """Return every problem in the files of the project and in the values given for its film, for one ratio.

    Without a ratio the own one of the project counts, and ``platform`` checks the project as if ``reel.json`` named
    this one. The elements in ``reel.json`` are written for the ``format`` next to them, so another ratio leaves them
    out.
    """
    path = project_dir / "data" / "reel.json"
    if not path.exists():
        return [f"missing file: {path}"]
    try:
        config = read_object(path) | ({"platform": platform} if platform else {})
    except SpecError as error:
        return error.problems
    own = settings.own_ratio(config)
    problems = validate_config(config) or (margin_problems(config) if ratio in (None, own) else [])
    problems += _mask_problems(path.parent)
    unused = [] if settings.engine_file(project_dir) else params.without_film(given)
    return problems + _engine_problems(path.parent, ratio or own, given, platform) + unused
