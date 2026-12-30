"""The parts of a text film that a scene shows, and the captions over them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from typing import Any

from reelskit.delivery.profiles import VERTICAL, Platform, Ratio
from reelskit.delivery.timing import first_frame
from reelskit.film.background import Background
from reelskit.film.clip_fill import Fill
from reelskit.film.effects import Shadow, is_hex_color
from reelskit.film.layout import Position, TextBlock, grown, placed, require_known
from reelskit.film.look import LUT_SUFFIX, Grade
from reelskit.film.speed import speed_of
from reelskit.film.stabilize import strength
from reelskit.film.window import points_of
from reelskit.standards import (
    AI_LABEL_SIZE,
    AI_LABEL_Y,
    ANIMATIONS,
    DEFAULT_TRANSITION_S,
    MAX_ANIMATION_S,
    MAX_BOOMERANG_S,
    MAX_TEXT_SIZE,
    MAX_TRANSITION_S,
    MIN_BOOMERANG_S,
    MIN_CROP_PX,
    MIN_TEXT_SIZE,
)

CLIP_FITS = ("cover", "contain", "follow")
TRANSITIONS = ("fade", "slide", "wipe", "zoom", "push")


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
class Image:
    """Picture or sticker of a scene. ``x``, ``y`` and ``w`` place it straight, ``rotate`` turns it around its center.

    ``start`` and ``end`` are seconds of the film, without them it shows as long as its scene.
    """

    file: str
    x: int
    y: int
    w: int
    rotate: float = 0
    start: float | None = None
    end: float | None = None
    radius: int = 0
    shadow: Shadow | None = None

    def __post_init__(self) -> None:
        if self.w < 1:
            raise ValueError(f"the picture {self.file} needs a w of at least 1 px")
        if self.radius < 0:
            raise ValueError(f"the radius of the picture {self.file} cannot be negative")
        if not -360 <= self.rotate <= 360:
            raise ValueError(f"rotate of the picture {self.file} must be from -360 to 360 degrees")

    def grown(self, factor: float) -> Image:
        x, y, w, radius = (round(value * factor) for value in (self.x, self.y, self.w, self.radius))
        shadow = self.shadow.grown(factor) if self.shadow else None
        return replace(self, x=x, y=y, w=w, radius=radius, shadow=shadow)


@dataclass(frozen=True, slots=True)
class Clip(Fill):
    """Own video behind the texts. ``volume`` is applied after the loudness target, and 0 leaves its sound out.

    ``stabilize`` is true, false or a strength, and ``speed`` a number or the points of a ramp. The last ``hold``
    seconds of the scene keep one picture, without sound. ``boomerang`` seconds of the video play forward, backward
    and again until the scene ends. ``crop`` is the x, y, width and height of the only part of the picture that is used.
    """

    file: str
    from_s: float = 0
    fit: str = "cover"
    volume: float = 0
    stabilize: object = False
    hold: float = 0
    speed: object = 1
    lut: str | None = None
    grade: Grade | None = None
    focus: object = None
    reframe: str | None = None
    boomerang: float | None = None
    crop: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        if self.from_s < 0:
            raise ValueError("from_s cannot be negative")
        if self.hold < 0:
            raise ValueError("hold cannot be negative")
        if self.fit not in CLIP_FITS:
            raise ValueError(f"fit must be {' or '.join(CLIP_FITS)}, not {self.fit!r}")
        if (self.fit == "follow") != (self.reframe is not None):
            raise ValueError("the fit follow and reframe, the file with the path, go together")
        if not 0 <= self.volume <= 1:
            raise ValueError("volume must be from 0 (no sound) to 1 (full)")
        for name, value in (("fill_color", self.fill_color), ("fill_end_color", self.fill_end_color)):
            if value is not None and not is_hex_color(value):
                raise ValueError(f"invalid {name}: {value}")
        self.check_fill(self.fit)
        strength(self.stabilize)
        speed_of(self.speed)
        if self.focus is not None:
            if self.fit != "cover":
                raise ValueError(f"focus: only for a clip with the fit cover, not {self.fit}")
            if not isinstance(self.focus, str):
                points_of(self.focus)
        if self.crop is not None:
            self._check_crop(self.crop)
        if self.boomerang is not None:
            self._check_boomerang(self.boomerang)
        if self.lut is not None and not self.lut.lower().endswith(LUT_SUFFIX):
            raise ValueError(f"lut must be a {LUT_SUFFIX} file, not {self.lut!r}")

    def _check_crop(self, crop: tuple[int, ...]) -> None:
        if len(crop) != 4 or min(crop[:2]) < 0 or min(crop[2:]) < MIN_CROP_PX:
            raise ValueError(f"crop must be [x, y, width, height] with a width and height of {MIN_CROP_PX} px or more")
        if self.focus is not None or self.reframe is not None:
            raise ValueError("crop does not go together with focus or reframe")

    def _check_boomerang(self, seconds: float) -> None:
        if not MIN_BOOMERANG_S <= seconds <= MAX_BOOMERANG_S:
            raise ValueError(f"boomerang must be from {MIN_BOOMERANG_S:g} to {MAX_BOOMERANG_S:g} seconds of the video")
        if self.volume:
            raise ValueError("boomerang: a clip that plays backward has no sound, set its volume to 0")
        if isinstance(self.speed, list) or self.focus is not None:
            raise ValueError("boomerang: does not go together with a speed ramp or focus")


@dataclass(frozen=True, slots=True)
class Transition:
    """How a scene replaces the picture before it, in the first ``length`` seconds of the scene."""

    type: str
    length: float = DEFAULT_TRANSITION_S

    def __post_init__(self) -> None:
        if self.type not in TRANSITIONS:
            raise ValueError(f"unknown transition '{self.type}', use one of: {', '.join(TRANSITIONS)}")
        if not 0 < self.length <= MAX_TRANSITION_S:
            limits = f"above 0 and at most {MAX_TRANSITION_S:g} s"
            raise ValueError(f"the length of a transition is {self.length:g}, it must be {limits}")


@dataclass(frozen=True, slots=True, kw_only=True)
class ScenePosition(Position):
    """Values that a scene has only in one ratio. Its ``boxes`` and ``images`` replace all of those of the scene."""

    boxes: tuple[Box, ...] | None = None
    logo: Logo | None = None
    images: tuple[Image, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Scene(TextBlock):
    """Part of a film with one text of its own, or with several ``texts``. Only a scene with a clip needs no text.

    ``name`` is never shown. A sound uses it to follow the scene.
    """

    start: float
    end: float
    name: str = ""
    text: str = ""
    texts: tuple[TextBlock, ...] = ()
    boxes: tuple[Box, ...] = ()
    logo: Logo | None = None
    images: tuple[Image, ...] = ()
    clip: Clip | None = None
    enter: str = "fade"
    exit: str = "none"
    enter_s: float | None = None
    exit_s: float | None = None
    fade_out_s: float = 0
    transition: Transition | None = None
    background: str | Background | None = None
    ratios: Mapping[str, ScenePosition] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.text.strip() and not self.texts and self.clip is None:
            raise ValueError("text cannot be empty, only a scene with a clip can go without it")
        if not 0 <= self.start < self.end:
            text = self.text or next((block.text for block in self.texts), "")
            name = text[:20] or (self.clip.file if self.clip else "")
            raise ValueError(f"scene '{name}': start must be lower than end")
        self._check_animations()
        self._check_images()
        length = self.end - self.start
        if not 0 <= self.fade_out_s <= length:
            raise ValueError(f"fade_out_s is {self.fade_out_s:g}, it must be from 0 to {length:g} s, the scene length")
        if self.transition and self.transition.length > length:
            raise ValueError(f"the transition lasts {self.transition.length:g} s, longer than its scene")
        if self.clip and self.clip.hold >= self.end - self.start:
            raise ValueError(f"hold of the clip {self.clip.file} must be shorter than its scene")
        if self.texts:
            self._check_texts()
        else:
            self.check_layout()
        if not is_hex_color(self.color):
            raise ValueError(f"invalid color: {self.color}")
        if isinstance(self.background, str) and not is_hex_color(self.background):
            raise ValueError(f"invalid background color: {self.background}")
        self.check_ratios()

    def _check_animations(self) -> None:
        for name, kind, seconds in (("enter", self.enter, self.enter_s), ("exit", self.exit, self.exit_s)):
            if kind not in ANIMATIONS:
                raise ValueError(f"unknown {name} '{kind}', use one of: {', '.join(ANIMATIONS)}")
            if seconds is not None and not 0 < seconds <= MAX_ANIMATION_S:
                raise ValueError(f"{name}_s is {seconds:g}, it must be above 0 and at most {MAX_ANIMATION_S:g} s")

    def _check_images(self) -> None:
        limits = f"within {self.start:g} and {self.end:g} s, the time of the scene"
        for image in self.images:
            start = self.start if image.start is None else image.start
            end = self.end if image.end is None else image.end
            if not self.start <= start < end <= self.end:
                raise ValueError(f"the picture {image.file}: start and end must be {limits}, with start first")

    def _check_texts(self) -> None:
        own = {item.name for item in fields(TextBlock)} - {"start", "ratios"}
        if unused := [
            item.name for item in fields(self) if item.name in own and getattr(self, item.name) != item.default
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
        shared = ("start", "end", "enter", "exit", "enter_s", "exit_s", "fade_out_s")
        times: dict[str, Any] = {name: getattr(self, name) for name in shared}
        own = ({item.name: getattr(block, item.name) for item in fields(block)} for block in self.texts)
        given = ({name: value for name, value in values.items() if value is not None} for values in own)
        return tuple(Scene(**times | values) for values in given) or ((self,) if self.text.strip() else ())

    def placed(self, platform: Platform, ratio: Ratio = VERTICAL, headroom: int = 0) -> Scene:
        if self.texts:
            return replace(self, texts=tuple(placed(block, platform, ratio, headroom) for block in self.texts))
        return placed(self, platform, ratio, headroom)

    def grown(self, factor: float) -> Scene:
        if self.texts:
            return replace(self, texts=tuple(grown(block, factor) for block in self.texts))
        return grown(self, factor)

    def frames(self, fps: int) -> range:
        """Return the film frames from ``start`` up to, not including, ``end``, unmoved by rounded seconds."""
        return range(first_frame(self.start, fps), first_frame(self.end, fps))


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptionPosition:
    """Values that the captions have only in one ratio."""

    size: int | None = None
    y: int | None = None


@dataclass(frozen=True, slots=True)
class AiLabel:
    """Visible "made with AI" label. ``end`` None keeps it until the last frame."""

    text: str
    y: int = AI_LABEL_Y
    size: int = AI_LABEL_SIZE
    start: float = 0
    end: float | None = None

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("text cannot be empty")
        if not MIN_TEXT_SIZE <= self.size <= MAX_TEXT_SIZE:
            raise ValueError(f"size must be from {MIN_TEXT_SIZE} to {MAX_TEXT_SIZE} px")
        if self.start < 0 or (self.end is not None and self.end <= self.start):
            raise ValueError("start must be 0 or more and end must be after start")


@dataclass(frozen=True, slots=True)
class Waveform:
    """A moving line of the ``voice`` or ``audio`` of a text film. Without ``y`` it lies in the middle."""

    color: str = "#FFFFFF"
    y: int | None = None
    height: int = 360

    def __post_init__(self) -> None:
        if not is_hex_color(self.color):
            raise ValueError(f"invalid color: {self.color}")
        if self.height < 2 or (self.y is not None and self.y < 0):
            raise ValueError("height must be 2 or more and y 0 or more")


@dataclass(frozen=True, slots=True)
class Captions:
    """Captions of a text film from a ``captions.json`` file. ``y`` is the top of the first line, as for a scene."""

    file: str
    size: int = 56
    color: str = "#FFFFFF"
    y: int = 1100
    font: str | None = None
    box_color: str | None = None
    ratios: Mapping[str, CaptionPosition] = field(default_factory=dict)

    def __post_init__(self) -> None:
        require_known(self.ratios)
        for name, value in (("color", self.color), ("box_color", self.box_color)):
            if value is not None and not is_hex_color(value):
                raise ValueError(f"invalid {name}: {value}")
