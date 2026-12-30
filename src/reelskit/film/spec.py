from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from math import log10
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import PLATFORMS, VERTICAL, Platform, Ratio, ratio_of
from reelskit.delivery.settings import default_for, own_ratio, read_json
from reelskit.film.background import FILM, Background
from reelskit.film.fit import fitting_size
from reelskit.film.font import readable_font
from reelskit.film.layout import TextBlock, place_problem
from reelskit.film.progress_bar import Progress
from reelskit.film.ratios import Change
from reelskit.film.scene import AiLabel, Box, Captions, Logo, Scene, Waveform
from reelskit.project import language, mask, params, theme
from reelskit.project.mask import Mask
from reelskit.schema import SpecError, build, read_object
from reelskit.sound.target import TargetFields
from reelskit.standards import LAYOUT_SIZE, MIN_FIT_TEXT_SIZE, MIN_TEXT_SIZE, MUSIC_FITS

VOICE, MUSIC, EFFECT = TRACK_ROLES = ("voice", "music", "effect")
COMPOSITION_DEFAULTS = {
    "provider": "hyperframes",
    "size": list(LAYOUT_SIZE),
    "background": "#000000",
    "font": "",
    "scenes": [],
}


@dataclass(frozen=True, slots=True)
class Audio:
    """Own music or voice. ``volume`` is applied after the loudness target, so 0.5 makes the film 6 dB quieter."""

    file: str
    start_s: float = 0
    volume: float = 1
    fade_in_s: float = 0
    fade_out_s: float = 0
    fit: str = ""

    def __post_init__(self) -> None:
        if not 0 < self.volume <= 1:
            raise ValueError("volume must be above 0 and at most 1")
        if min(self.start_s, self.fade_in_s, self.fade_out_s) < 0:
            raise ValueError("start_s, fade_in_s and fade_out_s cannot be negative")
        if self.fit and self.fit not in MUSIC_FITS:
            raise ValueError(f"fit must be {' or '.join(MUSIC_FITS)}, not '{self.fit}'")


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundTrack(Audio):
    """Sound that starts at its own time: ``at`` seconds after the start of the film, or of the scene with a name.

    The volumes of tracks only set the balance between them, because the finished mix is brought to the target.
    """

    role: str
    at: float = 0
    scene: str | None = None

    def __post_init__(self) -> None:
        Audio.__post_init__(self)
        if self.role not in TRACK_ROLES:
            raise ValueError(f"role must be {VOICE}, {MUSIC} or {EFFECT}, not '{self.role}'")
        if self.at < 0 and self.scene is None:
            raise ValueError(
                f"at is {self.at:g}, it must be 0 or more. Only a sound tied to a scene can start before it"
            )


@dataclass(frozen=True, slots=True)
class Remotion:
    """The composition of a Remotion film and the values that it gets."""

    id: str
    props: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FilmSpec(TargetFields):
    """Text film made of scenes, or a HyperFrames film whose picture and sound come from its ``composition``."""

    duration_s: float
    size: tuple[int, int]
    background: str | Background
    font: str
    scenes: tuple[Scene, ...]
    fps: int = 30
    provider: str = "ffmpeg"
    target_lufs: float | None = None
    audio_lufs: float | None = None
    logo: str | None = None
    audio: Audio | None = None
    captions: Captions | None = None
    ai_label: AiLabel | None = None
    mask: Mask | None = None
    progress: Progress | None = None
    waveform: Waveform | None = None
    voice: Audio | None = None
    music: Audio | None = None
    duck_db: float | None = None
    composition: str | None = None
    remotion: Remotion | None = None
    tracks: tuple[SoundTrack, ...] = ()
    lut: str | None = None
    params: Mapping[str, params.Value] = field(default_factory=dict)

    @property
    def ratio(self) -> Ratio:
        """Return the shape of the film. A wrong size has its own message, so it counts as 9:16 here."""
        return ratio_of(*self.size) or VERTICAL

    @property
    def sounds(self) -> dict[str, Audio]:
        """Return the sound files of the film by the name of their field."""
        files = {"audio": self.audio, "voice": self.voice, "music": self.music}
        return {name: sound for name, sound in files.items() if sound is not None}

    @property
    def backgrounds(self) -> dict[int, Background]:
        """Return the backgrounds that are no plain color, by scene number from 0, the film's own as ``FILM``."""
        found = [(FILM, self.background), *((index, scene.background) for index, scene in enumerate(self.scenes))]
        return {number: look for number, look in found if isinstance(look, Background)}

    @property
    def recordings(self) -> list[str]:
        """Own video, picture and sound files that the film shows or plays."""
        clips = [scene.clip for scene in self.scenes if scene.clip]
        shown = [file for clip in clips for file in (clip.file, clip.fill_image, clip.lut) if file]
        behind = [look.file for look in self.backgrounds.values() if look.file]
        behind += [self.lut] if self.lut else []
        placed_on = [image.file for scene in self.scenes for image in scene.images]
        return [*shown, *behind, *placed_on, *(sound.file for sound in (*self.sounds.values(), *self.tracks))]

    @property
    def volume_db(self) -> float:
        """Difference between the finished film and its target, which is the volume of the loudest of its sounds.

        The volumes of ``tracks``, or of a voice and music, only set the balance, so their mix counts as one full sound.
        """
        volumes = [scene.clip.volume for scene in self.scenes if scene.clip and scene.clip.volume]
        is_mix = self.tracks or (self.voice and self.music)
        volumes += [1] if is_mix else [sound.volume for sound in self.sounds.values()]
        return 20 * log10(max(volumes, default=1))

    @property
    def expected_lufs(self) -> float:
        """Loudness of the finished film."""
        return self.lufs + self.volume_db

    @property
    def blocks(self) -> dict[str, Scene]:
        """Return every text by the name that messages use."""
        return {
            f"scene {index}" + (f", text {number}" if scene.texts else ""): block
            for index, scene in enumerate(self.scenes, start=1)
            for number, block in enumerate(scene.blocks, start=1)
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], platform: Platform = PLATFORMS["all"], ratio: Ratio | None = None
    ) -> FilmSpec:
        """Read ``film.json`` for one ratio, or for the one of its ``size``.

        A film with a composition needs no background, font or scenes.
        """
        spec = build(cls, COMPOSITION_DEFAULTS | data if data.get("composition") else data, "film.json")
        if spec.size == spec.ratio.layout:
            spec = spec.reshaped(Change(spec.ratio, ratio or spec.ratio, platform))
        spec = spec.fitted(platform).graded()
        headroom = 0
        if spec.progress is not None:
            headroom = spec.progress.headroom if spec.progress.y is None else 0
            spec = replace(spec, progress=spec.progress.resolved(platform, spec.ratio))
        problems = {name: place_problem(block, platform, spec.ratio, headroom) for name, block in spec.blocks.items()}
        if found := [f"film.json: {name}: {problem}" for name, problem in problems.items() if problem]:
            raise SpecError(found)
        return replace(spec, scenes=tuple(scene.placed(platform, spec.ratio, headroom) for scene in spec.scenes))

    def graded(self) -> FilmSpec:
        """Give the LUT of the film to every clip of a scene that has none of its own."""
        if self.lut is None:
            return self
        scenes = tuple(
            replace(scene, clip=replace(scene.clip, lut=self.lut)) if scene.clip and not scene.clip.lut else scene
            for scene in self.scenes
        )
        return replace(self, scenes=scenes)

    def fitted(self, platform: Platform) -> FilmSpec:
        """Make each text with ``fit`` smaller until its widest line fits the width of the frame."""
        problems: list[str] = []
        if (self.voice and self.voice.fit) or any(track.fit for track in self.tracks):
            problems.append("film.json: fit works only on music and audio, not on voice or tracks")
        if wave := self.waveform:
            if self.provider != "ffmpeg" or not (self.voice or self.audio):
                problems.append("film.json: waveform needs the ffmpeg provider and a voice or audio")
            if (wave.y or 0) + wave.height > self.size[1]:
                problems.append(f"film.json: waveform ends below the frame of {self.size[1]} px, lower y or height")

        def fit[Block: TextBlock](block: Block, name: str) -> Block:
            if not block.fit or block.size < MIN_TEXT_SIZE:
                return block
            font = readable_font(Path(block.font or self.font))
            size = fitting_size(block, font, platform, self.ratio)
            if size < min(block.size, MIN_FIT_TEXT_SIZE):
                advice = "shorten it or break it into lines"
                problems.append(
                    f"film.json: {name}: the text is too wide, it fits only at {size} px, below the smallest readable "
                    f"{MIN_FIT_TEXT_SIZE} px, {advice}"
                )
            return replace(block, size=max(size, 1))

        scenes: list[Scene] = []
        for index, scene in enumerate(self.scenes, start=1):
            if scene.texts:
                texts = tuple(
                    fit(block, f"scene {index}, text {number}") for number, block in enumerate(scene.texts, 1)
                )
                scenes.append(replace(scene, texts=texts))
            else:
                scenes.append(fit(scene, f"scene {index}"))
        if problems:
            raise SpecError(problems)
        return replace(self, scenes=tuple(scenes))

    def reshaped(self, change: Change) -> FilmSpec:
        if self.composition is not None and change.base != change.target:
            raise SpecError([f"film.json: {change.composition_problem()}"])
        scenes = tuple(change.scene(scene) for scene in self.scenes)
        if found := change.problems(self.scenes):
            raise SpecError([f"film.json: {problem}" for problem in found])
        captions = change.captions(self.captions) if self.captions else None
        return replace(self, size=change.target.layout, scenes=scenes, captions=captions)

    def scaled(self, factor: float) -> FilmSpec:
        """Return the film with every position and font size multiplied, so that text stays sharp at any size."""

        def grow(value: int) -> int:
            return round(value * factor)

        scenes = tuple(
            replace(
                scene.grown(factor),
                boxes=tuple(Box(grow(box.x), grow(box.y), grow(box.w), grow(box.h), box.color) for box in scene.boxes),
                logo=Logo(grow(scene.logo.x), grow(scene.logo.y), grow(scene.logo.w)) if scene.logo else None,
                images=tuple(image.grown(factor) for image in scene.images),
                clip=scene.clip.grown(factor) if scene.clip else None,
            )
            for scene in self.scenes
        )
        progress = self.progress.grown(factor) if self.progress else None
        size = grow(self.size[0]), grow(self.size[1])
        label = self.ai_label
        if label:
            label = replace(label, y=grow(label.y), size=grow(label.size))
        wave = self.waveform
        if wave:
            wave = replace(wave, y=None if wave.y is None else grow(wave.y), height=grow(wave.height))
        return replace(self, size=size, scenes=scenes, progress=progress, ai_label=label, waveform=wave)

    @property
    def fonts(self) -> dict[str, str]:
        """Map each font path to its file name inside the render directory."""
        paths = dict.fromkeys([self.font, *(block.font for block in self.blocks.values() if block.font)])
        if self.captions and self.captions.font:
            paths[self.captions.font] = None
        return {path: f"font{index}.ttf" for index, path in enumerate(paths)}


def load_spec(
    path: Path, ratio: Ratio | None = None, given: params.Given = params.NOTHING, *, platform: Platform | None = None
) -> FilmSpec:
    """Read a film for one ratio and one platform, which moves the named places. ``given`` fills its texts.

    Without them ``reel.json`` next to it names both. A wrong platform there counts as all of them, because every
    command reports it anyway.
    """
    config = read_json(path.with_name("reel.json"))
    platform = platform or PLATFORMS.get(default_for(config, "platform").value, PLATFORMS["all"])
    data = read_object(path)
    chosen = params.choose(data, path.name, given)
    values = language.texts(path.parent, chosen.values)
    data = language.captions(params.fill_texts(params.without_rules(data), values, path.name), path.parent)
    spec = FilmSpec.from_dict(theme.apply(data, Path.cwd()), platform, ratio or own_ratio(config))
    spoken = Path(spec.captions.file) if spec.captions else None
    return replace(spec, params=chosen.values, mask=mask.load(path.parent, spoken))
