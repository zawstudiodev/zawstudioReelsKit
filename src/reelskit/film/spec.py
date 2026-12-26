from __future__ import annotations

import re
from dataclasses import asdict, dataclass, fields, replace
from math import log10
from pathlib import Path
from typing import Any, Self

from reelskit.delivery.profiles import PLATFORMS, Platform, Zones
from reelskit.delivery.settings import read_json
from reelskit.delivery.timing import first_frame
from reelskit.film import guide_files
from reelskit.film.clip_fill import Fill
from reelskit.film.clip_layout import Place, SlotLayout, Stage
from reelskit.film.guide_files import FOLLOW, GUIDED_FITS, ZOOM, GuideFiles
from reelskit.film.layout import TextBlock, grown, place_problem, placed
from reelskit.film.screen_zoom import Recording
from reelskit.film.subject_path import Subject
from reelskit.project import theme
from reelskit.schema import SpecError, build, read_object
from reelskit.standards import LAYOUT_SIZE, MAX_CURSOR_SCALE, TARGET_LUFS

CLIP_FITS = ("cover", "contain", "zoom", "follow")
PICTURE_TYPES = (".jpeg", ".jpg", ".png", ".webp")
COMPOSITION_DEFAULTS = {
    "provider": "hyperframes",
    "size": list(LAYOUT_SIZE),
    "background": "#000000",
    "font": "",
    "scenes": [],
}
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(value: str) -> bool:
    return _HEX_COLOR.match(value) is not None


@dataclass(frozen=True, slots=True)
class Box:
    x: int
    y: int
    w: int
    h: int
    color: str

    def __post_init__(self) -> None:
        if not is_hex_color(self.color):
            raise ValueError(f"invalid box color: {self.color}")
        if self.w <= 0 or self.h <= 0:
            raise ValueError("a box needs a positive width and height")


@dataclass(frozen=True, slots=True)
class Logo:
    x: int
    y: int
    w: int


@dataclass(frozen=True, slots=True)
class Clip(Fill):
    """Own video or picture behind the texts.

    ``volume`` is applied after the loudness target, and 0 leaves its sound out. ``focus`` is the point that a crop
    keeps, as shares of the width and the height of the picture. Without it the middle stays. With the fit ``zoom`` a
    camera follows the points in ``zoom.json``, and only then a click has a ring and the recording a drawn cursor.
    With the fit ``follow`` the crop follows the subject of a video along its path in ``reframe.json``.
    """

    file: str
    from_s: float = 0
    fit: str = "cover"
    volume: float = 0
    focus: tuple[float, float] | None = None
    ring_color: str | None = None
    cursor_scale: float | None = None

    def __post_init__(self) -> None:
        if self.from_s < 0:
            raise ValueError("from_s cannot be negative")
        if self.is_picture and self.from_s:
            raise ValueError("from_s: only for a video, not for a picture")
        if self.fit not in CLIP_FITS:
            raise ValueError(f"fit must be {', '.join(CLIP_FITS[:-1])} or {CLIP_FITS[-1]}, not {self.fit!r}")
        if not 0 <= self.volume <= 1:
            raise ValueError("volume must be from 0 (no sound) to 1 (full)")
        if self.focus is not None and not all(0 <= share <= 1 for share in self.focus):
            raise ValueError("focus must be two shares of the picture from 0 to 1, for example [0.5, 0.3]")
        for name in ("fill_color", "fill_end_color", "ring_color"):
            value = getattr(self, name)
            if value is not None and not is_hex_color(value):
                raise ValueError(f"invalid {name}: {value}")
        self.check_fill(self.fit)
        self._check_camera()

    def _check_camera(self) -> None:
        if self.fit in GUIDED_FITS and self.focus is not None:
            raise ValueError(f"focus: not used with the fit {self.fit}, its points are in {GUIDED_FITS[self.fit]}")
        if self.fit == FOLLOW and self.is_picture:
            raise ValueError("fit follow: only for a video, show the subject of a picture with cover and focus")
        given = [name for name in ("ring_color", "cursor_scale") if getattr(self, name) is not None]
        if given and self.fit != ZOOM:
            raise ValueError(f"{', '.join(given)}: only for a clip with the fit zoom, not {self.fit}")
        if self.cursor_scale is not None and not 1 <= self.cursor_scale <= MAX_CURSOR_SCALE:
            raise ValueError(f"cursor_scale must be from 1 to {MAX_CURSOR_SCALE:g}")

    @property
    def is_picture(self) -> bool:
        return self.file.lower().endswith(PICTURE_TYPES)

    def guided(self, files: GuideFiles) -> Clip:
        """Return the clip with its entry in the files. Without one it stays as it is, and a check asks for it."""
        guide = files.guide(self.file, self.fit)
        if guide is None:
            return self
        return GuidedClip(**{field.name: getattr(self, field.name) for field in fields(Clip)}, guide=guide)


@dataclass(frozen=True, slots=True, kw_only=True)
class GuidedClip(Clip):
    """Clip with a camera and its entry in ``zoom.json`` or ``reframe.json``."""

    guide: Recording | Subject


@dataclass(frozen=True, slots=True, kw_only=True)
class Layout(SlotLayout):
    """Several clips or pictures in one scene. Each of them plays from the start of the scene."""

    slots: tuple[Clip, ...]

    def __post_init__(self) -> None:
        self.check_layout(len(self.slots))
        for name in ("fill_color", "fill_end_color", "border_color"):
            value = getattr(self, name)
            if value is not None and not is_hex_color(value):
                raise ValueError(f"invalid {name}: {value}")
        for number, slot in enumerate(self.slots, start=1):
            if given := [name for name in Fill.__dataclass_fields__ if getattr(slot, name) is not None]:
                raise ValueError(f"slot {number}: {', '.join(given)}: not used in a slot")

    def placed(self, start: float, size: tuple[int, int], zones: Zones) -> PlacedLayout:
        """Calculate the window of every slot in a frame of this size."""
        given = {field.name: getattr(self, field.name) for field in fields(Layout)}
        return PlacedLayout(**given, zones=zones, stages=self.arranged(len(self.slots), start, size, zones))


@dataclass(frozen=True, slots=True, kw_only=True)
class PlacedLayout(Layout):
    """Layout that knows where its slots are. The ``zones`` always belong to the frame of 1080 x 1920 px."""

    zones: Zones
    stages: tuple[Stage, ...]

    def grown(self, factor: float) -> Self:
        stages = tuple(stage.grown(factor) for stage in self.stages)
        lines = {name: round(getattr(self, name) * factor) for name in ("radius", "border", "shadow")}
        return replace(self, stages=stages, **lines)


@dataclass(frozen=True, slots=True, kw_only=True)
class Scene(TextBlock):
    """Part of a film with one text of its own, or with several ``texts``.

    Only a scene with a clip or a ``layout`` of several clips needs no text.
    """

    start: float
    end: float
    text: str = ""
    texts: tuple[TextBlock, ...] = ()
    boxes: tuple[Box, ...] = ()
    logo: Logo | None = None
    clip: Clip | None = None
    layout: Layout | None = None

    def __post_init__(self) -> None:
        if not self.text.strip() and not self.texts and not self.clips:
            raise ValueError("text cannot be empty, only a scene with a clip or a layout can go without it")
        if not 0 <= self.start < self.end:
            name = self.text[:20] or (self.clips[0].file if self.clips else "")
            raise ValueError(f"scene '{name}': start must be lower than end")
        if self.layout is not None:
            if self.clip is not None:
                raise ValueError("clip: not used with a layout, put it in one of the slots")
            self.layout.check_times(self.start, self.end)
        if self.texts:
            self._check_texts()
        else:
            self.check_layout()
        if not is_hex_color(self.color):
            raise ValueError(f"invalid color: {self.color}")

    def _check_texts(self) -> None:
        own = {field.name for field in fields(TextBlock)} - {"start"}
        if unused := [
            field.name for field in fields(self) if field.name in own and getattr(self, field.name) != field.default
        ]:
            raise ValueError(f"{', '.join(unused)}: not used with texts, each of the texts has its own")
        for number, block in enumerate(self.texts, start=1):
            if not is_hex_color(block.color):
                raise ValueError(f"text {number}: invalid color: {block.color}")
            if block.start is not None and not self.start <= block.start < self.end:
                limits = f"from {self.start:g} s and before {self.end:g} s, the time of the scene"
                raise ValueError(f"text {number}: start is {block.start:g}, it must be {limits}")

    @property
    def blocks(self) -> tuple[Scene, ...]:
        """Return each text as a scene of its own. A scene with one text is its only block, a clip alone has none."""
        times: dict[str, Any] = {"start": self.start, "end": self.end}
        own = ({name: value for name, value in asdict(block).items() if value is not None} for block in self.texts)
        return tuple(Scene(**times | values) for values in own) or ((self,) if self.text.strip() else ())

    @property
    def clips(self) -> tuple[Clip, ...]:
        """Return the clip of the scene, or those in the slots of its layout."""
        if self.layout is not None:
            return self.layout.slots
        return (self.clip,) if self.clip else ()

    @property
    def fills(self) -> tuple[Fill, ...]:
        """Return what fills the space around each clip. The first slot stands for the whole layout."""
        return (self.layout, *self.layout.slots[1:]) if self.layout is not None else self.clips

    @property
    def _slots(self) -> Layout | None:
        """Return the layout. The camera of a single clip gets one slot as large as the frame."""
        if self.clip is None or self.clip.fit not in GUIDED_FITS:
            return self.layout
        return Layout(slots=(self.clip,), places=(Place(0, 0, *LAYOUT_SIZE),))

    def placed(self, platform: Platform) -> Scene:
        slots = self._slots
        layout = slots.placed(self.start, LAYOUT_SIZE, platform.zones) if slots is not None else None
        scene = replace(self, layout=layout, clip=None if layout is not None else self.clip)
        if self.texts:
            return replace(scene, texts=tuple(placed(block, platform) for block in self.texts))
        return placed(scene, platform)

    def guided(self, files: GuideFiles) -> Scene:
        """Give every clip with a camera its points."""
        if self.layout is None:
            return self
        return replace(self, layout=replace(self.layout, slots=tuple(slot.guided(files) for slot in self.layout.slots)))

    def grown(self, factor: float) -> Scene:
        if self.texts:
            return replace(self, texts=tuple(grown(block, factor) for block in self.texts))
        return grown(self, factor)

    def frames(self, fps: int) -> range:
        """Return the film frames from ``start`` up to, not including, ``end``, unmoved by rounded seconds."""
        return range(first_frame(self.start, fps), first_frame(self.end, fps))


@dataclass(frozen=True, slots=True)
class Audio:
    """Own music or voice. ``volume`` is applied after the loudness target, so 0.5 makes the film 6 dB quieter."""

    file: str
    start_s: float = 0
    volume: float = 1
    fade_in_s: float = 0
    fade_out_s: float = 0

    def __post_init__(self) -> None:
        if not 0 < self.volume <= 1:
            raise ValueError("volume must be above 0 and at most 1")
        if min(self.start_s, self.fade_in_s, self.fade_out_s) < 0:
            raise ValueError("start_s, fade_in_s and fade_out_s cannot be negative")


@dataclass(frozen=True, slots=True)
class Captions:
    """Captions of a text film from a ``captions.json`` file. ``y`` is the top of the first line, as for a scene."""

    file: str
    size: int = 56
    color: str = "#FFFFFF"
    y: int = 1100
    font: str | None = None
    box_color: str | None = None

    def __post_init__(self) -> None:
        for name, value in (("color", self.color), ("box_color", self.box_color)):
            if value is not None and not is_hex_color(value):
                raise ValueError(f"invalid {name}: {value}")


@dataclass(frozen=True, slots=True)
class FilmSpec:
    """Text film made of scenes, or a HyperFrames film whose picture and sound come from its ``composition``."""

    duration_s: float
    size: tuple[int, int]
    background: str
    font: str
    scenes: tuple[Scene, ...]
    fps: int = 30
    provider: str = "ffmpeg"
    audio_lufs: float = TARGET_LUFS
    logo: str | None = None
    audio: Audio | None = None
    captions: Captions | None = None
    voice: Audio | None = None
    music: Audio | None = None
    duck_db: float | None = None
    composition: str | None = None

    @property
    def sounds(self) -> dict[str, Audio]:
        """Return the sound files of the film by the name of their field."""
        files = {"audio": self.audio, "voice": self.voice, "music": self.music}
        return {name: sound for name, sound in files.items() if sound is not None}

    @property
    def recordings(self) -> list[str]:
        """Own video, picture and sound files that the film shows or plays."""
        clips = [pair for scene in self.scenes for pair in zip(scene.clips, scene.fills, strict=True)]
        shown = [file for clip, fill in clips for file in (clip.file, fill.fill_image) if file]
        return [*shown, *(sound.file for sound in self.sounds.values())]

    @property
    def expected_lufs(self) -> float:
        """Loudness of the finished film, lowered by the volume of the loudest of its sounds.

        The volumes of a voice and music only set the balance between both, so their mix counts as one full sound.
        """
        volumes = [clip.volume for scene in self.scenes for clip in scene.clips if clip.volume]
        volumes += [1] if self.voice and self.music else [sound.volume for sound in self.sounds.values()]
        return self.audio_lufs + 20 * log10(max(volumes, default=1))

    @property
    def blocks(self) -> dict[str, Scene]:
        """Return every text by the name that messages use."""
        return {
            f"scene {index}" + (f", text {number}" if scene.texts else ""): block
            for index, scene in enumerate(self.scenes, start=1)
            for number, block in enumerate(scene.blocks, start=1)
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], platform: Platform = PLATFORMS["all"]) -> FilmSpec:
        """Read ``film.json``. A film with a composition needs no background, font or scenes."""
        spec = build(cls, COMPOSITION_DEFAULTS | data if data.get("composition") else data, "film.json")
        problems = {name: place_problem(block, platform) for name, block in spec.blocks.items()}
        if found := [f"film.json: {name}: {problem}" for name, problem in problems.items() if problem]:
            raise SpecError(found)
        return replace(spec, scenes=tuple(scene.placed(platform) for scene in spec.scenes))

    def scaled(self, factor: float) -> FilmSpec:
        """Return the film with every position and font size multiplied, so that text stays sharp at any size."""

        def grow(value: int) -> int:
            return round(value * factor)

        scenes = tuple(
            replace(
                scene.grown(factor),
                boxes=tuple(Box(grow(box.x), grow(box.y), grow(box.w), grow(box.h), box.color) for box in scene.boxes),
                logo=Logo(grow(scene.logo.x), grow(scene.logo.y), grow(scene.logo.w)) if scene.logo else None,
                clip=scene.clip.grown(factor) if scene.clip else None,
                layout=scene.layout.grown(factor) if scene.layout else None,
            )
            for scene in self.scenes
        )
        return replace(self, size=(grow(self.size[0]), grow(self.size[1])), scenes=scenes)

    @property
    def fonts(self) -> dict[str, str]:
        """Map each font path to its file name inside the render directory."""
        paths = dict.fromkeys([self.font, *(block.font for block in self.blocks.values() if block.font)])
        if self.captions and self.captions.font:
            paths[self.captions.font] = None
        return {path: f"font{index}.ttf" for index, path in enumerate(paths)}


def load_spec(path: Path) -> FilmSpec:
    """Read a film. The platform in ``reel.json`` next to it moves the named places.

    A wrong platform counts as all of them, because every command reports it anyway.
    """
    name = str(read_json(path.with_name("reel.json")).get("platform"))
    spec = FilmSpec.from_dict(theme.apply(read_object(path), Path.cwd()), PLATFORMS.get(name, PLATFORMS["all"]))
    guides = guide_files.load(path.parent, {clip.fit for scene in spec.scenes for clip in scene.clips})
    return replace(spec, scenes=tuple(scene.guided(guides) for scene in spec.scenes))
