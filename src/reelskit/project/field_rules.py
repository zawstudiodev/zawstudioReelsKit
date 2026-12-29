"""Description, limits and allowed values of each field, written as keywords of JSON Schema.

The types come from the dataclasses. Only what an editor can check in one field stands here. Rules between two fields,
or between a field and a file, belong to ``reels check``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from reelskit.delivery import picture_check
from reelskit.delivery.profiles import AUTO, CODECS, CONTENT, PLATFORMS, QUALITIES, RATIOS, SIZES
from reelskit.film.background import Background
from reelskit.film.clip_fill import FILLS
from reelskit.film.effects import Outline, Plate, Shadow
from reelskit.film.layout import ALIGNMENTS, PLACES, Position, TextBlock
from reelskit.film.look import Grade
from reelskit.film.progress_bar import STYLES, Progress
from reelskit.film.providers import PROVIDERS
from reelskit.film.scene import (
    CLIP_FITS,
    TRANSITIONS,
    AiLabel,
    Box,
    CaptionPosition,
    Captions,
    Clip,
    Image,
    Logo,
    Scene,
    ScenePosition,
    Transition,
    Waveform,
)
from reelskit.film.spec import TRACK_ROLES, Audio, FilmSpec, SoundTrack
from reelskit.motion.spec import MotionSpec
from reelskit.motion.timeline import TimelineFile
from reelskit.project.ai_label import DECISIONS as AI_LABEL_DECISIONS
from reelskit.project.captions import KINDS, SIDES, Caption, CaptionFile, Speaker, Word
from reelskit.project.config import ReelConfig
from reelskit.project.margins import Element
from reelskit.standards import (
    ANIMATIONS,
    DUCK_DB,
    FRAME_RATES,
    LAYOUT_SIZE,
    MAX_ANIMATION_S,
    MAX_DUCK_DB,
    MAX_DURATION_S,
    MAX_LINE_HEIGHT,
    MAX_LUFS,
    MAX_OUTLINE_PX,
    MAX_PLATE_PADDING_PX,
    MAX_SHADOW_PX,
    MAX_TEXT_SIZE,
    MAX_TRANSITION_S,
    MIN_DURATION_S,
    MIN_LINE_HEIGHT,
    MIN_LUFS,
    MIN_TEXT_SIZE,
    MUSIC_FITS,
    SAFE_MARGIN,
)

type Schema = dict[str, Any]

_RUN_FOLDER = "path from the folder where you run reels"
_NOT_EMPTY: Schema = {"pattern": r"\S", "patternErrorMessage": "The text cannot be empty."}
_WIDTH, _HEIGHT = LAYOUT_SIZE
_WIDEST, _HIGHEST = (max(sides) for sides in zip(*(ratio.layout for ratio in RATIOS.values()), strict=True))
_ACROSS: Schema = {"minimum": 0, "maximum": _WIDEST}
_DOWN: Schema = {"minimum": 0, "maximum": _HIGHEST}
_LENGTH: Schema = {"type": "number", "minimum": MIN_DURATION_S, "maximum": MAX_DURATION_S}
_SECONDS: Schema = {"type": "number", "minimum": 0}
_COLOR: Schema = {
    "pattern": r"^(#[0-9A-Fa-f]{6}|brand\..+)$",
    "patternErrorMessage": "Write #RRGGBB, such as #FFFFFF, or a brand color, such as brand.paper.",
}
_BRAND: Schema = {"type": "string", "pattern": r"^brand\."}
_TEXT_SIZE: Schema = {
    "anyOf": [{"type": "integer", "minimum": MIN_TEXT_SIZE, "maximum": MAX_TEXT_SIZE}, _BRAND],
}
_LOUDNESS = {"minimum": MIN_LUFS, "maximum": MAX_LUFS}


def _about(text: str, *limits: Mapping[str, Any], **keywords: Any) -> Schema:
    """Join a description with its keywords. ``default=None`` hides a default that depends on something else."""
    rule: Schema = {"description": text}
    for limit in (*limits, keywords):
        rule |= limit
    return rule


def _choice(values: Mapping[str, str]) -> Schema:
    """Allow only these names. VS Code shows the text of each one next to it."""
    return {"enum": list(values), "enumDescriptions": list(values.values())}


def _ending(ending: str) -> Schema:
    """Ask for a file name with this ending in small or capital letters."""
    letters = "".join(f"[{letter.upper()}{letter}]" for letter in ending)
    return {"pattern": rf"\.{letters}$", "patternErrorMessage": f"The name of the file must end with .{ending}."}


def _fps(choices: Iterable[str | int]) -> Schema:
    return {"enum": list(choices), "default": None}


_SIZES = [AUTO, *SIZES, *([size.width, size.height] for size in SIZES.values())]
_CONTENT = {AUTO: "the recommendation follows your footage"} | {
    name: content.reason for name, content in CONTENT.items()
}

FIELDS: dict[type, dict[str, Schema]] = {
    ReelConfig: {
        "slug": _about("Name of the project folder."),
        "format": _about("Shape of the picture that commands use without --ratio.", enum=list(RATIOS)),
        "resolution": _about("Output size: a name, or its width and height in px.", enum=_SIZES),
        "fps": _about("Frames per second. auto takes the recommendation.", _fps((AUTO, *FRAME_RATES))),
        "duration_s": _about("Planned length of the film in seconds.", _LENGTH),
        "target_seconds": _about(
            "Wanted length in seconds. reels check and reels render warn when the film differs by over 1 s.",
            _LENGTH,
            type=["number", "null"],
        ),
        "elements": _about("Important parts of the picture, checked against the safe margins."),
        "content": _about("Kind of film. It decides the recommended frame rate.", _choice(_CONTENT)),
        "codec": _about("Video format of the film. h264 is the one for upload.", enum=list(CODECS), default="h264"),
        "platform": _about("Where the film goes. It decides the covered zones.", enum=list(PLATFORMS), default=None),
        "ai_label": _about(
            "Your decision about the AI label of this film: shown in the film, set on the post, or not needed.",
            enum=[*AI_LABEL_DECISIONS, None],
            default=None,
        ),
        "quality": _about(
            "Effort of the render.", _choice({name: item.purpose for name, item in QUALITIES.items()}), default=None
        ),
        "keep_versions": _about("true saves every finished film as a version of its own."),
        "loop": _about("true checks after each full render if the film loops smoothly.", type="boolean"),
        "lines": _about("Texts of the film, a note for you and your agent. No command reads it."),
        "allowed_parts": _about("Black, frozen or silent parts that belong in the film."),
        "title": _about("Title that the film file carries."),
        "author": _about("Author that the film file carries."),
        "description": _about("Description that the film file carries."),
        "language": _about("Language of the voice, such as pl or pol, written on the sound track.", type="string"),
        "date": _about("Date of the film, such as 2026-12-31, written into the film file."),
        "target_lufs": _about("Loudness target of the film in LUFS.", _LOUDNESS, type=["number", "null"]),
        "loudness_lufs": _about(
            "Older versions wrote this number.",
            default=None,
            deprecationMessage="No command reads loudness_lufs. The target is target_lufs here or in the film file.",
        ),
    },
    Element: {
        "name": _about("Name that messages use."),
        "x": _about("Left edge in px.", minimum=SAFE_MARGIN, maximum=_WIDEST - SAFE_MARGIN),
        "width": _about("Width in px.", minimum=0, maximum=_WIDEST - 2 * SAFE_MARGIN),
        "y": _about("Top edge in px, only together with height."),
        "height": _about("Height in px, only together with y.", minimum=0),
    },
    picture_check.Part: {
        "kind": _about("What the check may ignore here.", _choice(picture_check.TITLES)),
        "start": _about("Start in seconds.", minimum=0),
        "end": _about("End in seconds, later than start.", exclusiveMinimum=0),
    },
    MotionSpec: {
        "page": _about(f"HTML page of the film, {_RUN_FOLDER}."),
        "duration": _about("Length of the film in seconds.", _LENGTH),
        "score": _about(f"Python file with a compose() function that returns the sound, {_RUN_FOLDER}.", _ending("py")),
        "width": _about("Width of the page layout in px.", enum=[_WIDTH]),
        "height": _about("Height of the page layout in px.", enum=[_HEIGHT]),
        "fps": _about("Frames per second. Without it reel.json or the recommendation decides.", _fps(FRAME_RATES)),
        "samples": _about(
            "Pictures per frame that make the motion blur. Without it the quality decides.", minimum=1, default=None
        ),
        "shutter": _about("Part of each frame with an open shutter. More of it blurs more.", minimum=0, maximum=1),
        "target_lufs": _about("Loudness target of the film in LUFS.", _LOUDNESS),
        "chapters": _about("Named parts of a film longer than a minute, written into the film file."),
        "audio_lufs": _about("Older name of target_lufs.", _LOUDNESS),
        "allow_network": _about("Addresses outside the film that the page may use, such as https://example.com."),
        "allow_folders": _about(f"Folders outside the project that the page may read, each a {_RUN_FOLDER}."),
    },
    Background: {
        "gradient": _about("Two colors, from the top of the frame down."),
        "picture": _about(f"Picture that covers the frame, {_RUN_FOLDER}."),
        "clip": _about(f"Video that covers the frame, without its sound, {_RUN_FOLDER}."),
        "from_s": _about("Second of the clip from which it plays.", minimum=0),
        "move": _about("Turn the gradient or zoom slowly into the picture."),
        "dim": _about("How much darker the background is: 0 as it is, 1 black.", minimum=0, maximum=1),
    },
    FilmSpec: {
        "duration_s": _about("Length of the film in seconds.", _LENGTH),
        "size": _about(
            "Layout in which the positions are written. Choose the output size with --size.",
            enum=[list(ratio.layout) for ratio in RATIOS.values()],
        ),
        "background": _about(
            "Color as #RRGGBB or a brand color such as brand.paper, or a gradient, a picture or a clip.", _COLOR
        ),
        "font": _about(f"Font file, {_RUN_FOLDER}, or a brand font such as brand.title."),
        "scenes": _about("Parts of the film with their texts."),
        "fps": _about("Frames per second. Without it reel.json or the recommendation decides.", _fps(FRAME_RATES)),
        "provider": _about("Program that draws the film.", enum=list(PROVIDERS)),
        "target_lufs": _about("Loudness target of the film in LUFS.", _LOUDNESS),
        "audio_lufs": _about("Older name of target_lufs.", _LOUDNESS),
        "lut": _about(f"Color look as a .cube file for every clip without its own, {_RUN_FOLDER}."),
        "logo": _about(f"Picture of the logo, {_RUN_FOLDER}, or a brand logo such as brand.logo."),
        "audio": _about("Your own music or voice. Use voice and music for both together."),
        "captions": _about("Captions shown over the film."),
        "ai_label": _about('Visible "made with AI" label, such as {"text": "Made with AI", "start": 0, "end": 3}.'),
        "voice": _about("Voice, with music under it."),
        "music": _about("Music under the voice."),
        "duck_db": _about(
            f"How much the music gets quieter while the voice speaks, in dB. Without it {DUCK_DB:g}.",
            minimum=0,
            maximum=MAX_DUCK_DB,
        ),
        "tracks": _about("Sounds that start at their own times: voices, music and effects."),
        "waveform": _about("Moving line of the voice or audio."),
        "progress": _about('Progress of a list, such as {"style": "segments", "skip_first": 1}.'),
        "composition": _about(f"index.html of a HyperFrames project, {_RUN_FOLDER}.", _ending("html")),
    },
    TextBlock: {
        "text": _about(r"Text on the screen. \n starts a new line.", _NOT_EMPTY),
        "start": _about("Moment in seconds when this text appears. Without it the start of the scene.", minimum=0),
        "size": _about("Font size in px or a brand size such as brand.headline.", _TEXT_SIZE),
        "color": _about("Text color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
        "y": _about("Top of the text in px. Use y or place, not both.", _DOWN),
        "place": _about("Named height of the text. Use place or y, not both.", enum=list(PLACES)),
        "align": _about("Side of the frame that the lines start from.", enum=list(ALIGNMENTS)),
        "line_height": _about(
            "Distance from line to line as a multiple of size.", minimum=MIN_LINE_HEIGHT, maximum=MAX_LINE_HEIGHT
        ),
        "fine_print": _about("Small legal text or a logo as text: `reels check` leaves out its size and reading time."),
        "fade_s": _about(
            "Seconds to fade in, or a brand duration such as brand.fade.",
            anyOf=[{"type": "number", "minimum": 0, "maximum": MAX_DURATION_S}, _BRAND],
        ),
        "font": _about(f"Font file of this text, {_RUN_FOLDER}, or a brand font. Without it the font of the film."),
        "fit": _about("Makes the size smaller until the widest line fits between the sides of the frame."),
        "outline": _about('Line around every letter, such as {"color": "#000000", "width": 4}.'),
        "shadow": _about('Shadow of the letters, such as {"x": 4, "y": 4}.'),
        "plate": _about('Rectangle behind each line, such as {"color": "#000000", "opacity": 0.6}.'),
        "ratios": _about("Size and place of this text in another shape, such as 1:1."),
    },
    Transition: {
        "type": _about("Kind of the change.", enum=list(TRANSITIONS)),
        "length": _about("Seconds that the change lasts.", exclusiveMinimum=0, maximum=MAX_TRANSITION_S),
    },
    Scene: {
        "name": _about("Name that a sound uses to follow this scene. It is never shown."),
        "start": _about("Start of the scene in seconds.", minimum=0),
        "end": _about("End of the scene in seconds, later than start.", exclusiveMinimum=0, maximum=MAX_DURATION_S),
        "text": _about(r"Text on the screen. \n starts a new line. Only a scene with a clip can go without it."),
        "texts": _about("Several texts instead of text, each with its own place and look."),
        "boxes": _about("Colored boxes behind the texts."),
        "logo": _about("Place of the logo in this scene."),
        "images": _about("Pictures and stickers, each with its own place and time, painted over the boxes."),
        "clip": _about("Your own video behind the texts."),
        "fade_out_s": _about("Seconds in which the texts fade out at the end of the scene.", minimum=0),
        "background": _about("Background of this scene, in place of the one of the film.", _COLOR),
        "enter": _about("How the texts appear.", enum=list(ANIMATIONS)),
        "exit": _about("How the texts leave before the end of the scene.", enum=list(ANIMATIONS)),
        "enter_s": _about(
            "Seconds until the whole text is there. Without it fade_s, or the length of the text.",
            exclusiveMinimum=0,
            maximum=MAX_ANIMATION_S,
        ),
        "exit_s": _about(
            "Seconds that the text takes to leave. Without it fade_out_s, fade_s or the length of the text.",
            exclusiveMinimum=0,
            maximum=MAX_ANIMATION_S,
        ),
        "transition": _about('How this scene replaces the picture before it, such as {"type": "slide"}.'),
        "ratios": _about("Size and place of the text, the boxes and the pictures in another shape, such as 1:1."),
    },
    Outline: {
        "color": _about("Color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
        "width": _about("Width in px.", minimum=1, maximum=MAX_OUTLINE_PX),
        "opacity": _about("1 is solid, 0.5 lets half of the picture through.", exclusiveMinimum=0, maximum=1),
    },
    Shadow: {
        "color": _about("Color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
        "x": _about("Move to the right in px.", minimum=-MAX_SHADOW_PX, maximum=MAX_SHADOW_PX),
        "y": _about("Move down in px.", minimum=-MAX_SHADOW_PX, maximum=MAX_SHADOW_PX),
        "opacity": _about("1 is solid, 0.5 lets half of the picture through.", exclusiveMinimum=0, maximum=1),
    },
    Plate: {
        "color": _about("Color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
        "opacity": _about("1 is solid, 0.5 lets half of the picture through.", exclusiveMinimum=0, maximum=1),
        "padding": _about("Space around the letters in px.", minimum=0, maximum=MAX_PLATE_PADDING_PX),
    },
    AiLabel: {
        "text": _about("Text of the label.", _NOT_EMPTY),
        "y": _about("Top of the label in px of the layout."),
        "size": _about("Size of the letters in px.", minimum=MIN_TEXT_SIZE, maximum=MAX_TEXT_SIZE),
        "start": _about("Second at which the label appears.", minimum=0),
        "end": _about("Second at which it goes away. Without it the label stays to the end."),
    },
    Waveform: {
        "color": _about("Color of the line as #RRGGBB or a brand color.", _COLOR),
        "y": _about("Top of the waveform in px. Without it the waveform is in the middle.", _DOWN),
        "height": _about("Height of the waveform in px.", minimum=2),
    },
    Progress: {
        "style": _about(
            "bar fills from the first counted scene to the last, segments has one part per scene, counter shows 3/5.",
            enum=list(STYLES),
        ),
        "color": _about("Color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
        "skip_first": _about("Scenes of the intro that do not count.", minimum=0),
        "skip_last": _about("Scenes of the ending that do not count.", minimum=0),
        "y": _about("Top in px. Without it below the part that the platform covers.", _DOWN),
        "width": _about("Width in px, centered. Without it as wide as the sides of the platform leave free.", _ACROSS),
    },
    Box: {
        "x": _about("Left edge in px.", _ACROSS),
        "y": _about("Top edge in px.", _DOWN),
        "w": _about("Width in px.", minimum=1, maximum=_WIDEST),
        "h": _about("Height in px.", minimum=1, maximum=_HIGHEST),
        "color": _about("Color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
    },
    Logo: {
        "x": _about("Left edge in px.", _ACROSS),
        "y": _about("Top edge in px.", _DOWN),
        "w": _about("Width in px. The height follows the picture.", minimum=1, maximum=_WIDEST),
    },
    Image: {
        "file": _about(f"PNG, JPEG or WebP picture, {_RUN_FOLDER}."),
        "x": _about("Left edge in px, before the picture is turned.", _ACROSS),
        "y": _about("Top edge in px, before the picture is turned.", _DOWN),
        "w": _about("Width in px. The height follows the picture.", minimum=1, maximum=_WIDEST),
        "rotate": _about("Degrees to turn it clockwise around its center.", minimum=-360, maximum=360),
        "start": _about("Second of the film at which it appears. Without it the start of the scene.", minimum=0),
        "end": _about("Second of the film at which it leaves. Without it the end of the scene.", exclusiveMinimum=0),
        "radius": _about("Radius of its rounded corners in px.", minimum=0),
        "shadow": _about('Shadow behind it in the shape of the picture, such as {"x": 8, "y": 8}.'),
    },
    Grade: {
        "exposure": _about("Factor of all colors."),
        "contrast": _about("Contrast around the pivot."),
        "red": _about("Factor of red."),
        "blue": _about("Factor of blue."),
        "pivot": _about("Brightness from 0 to 255 that the contrast keeps."),
    },
    Clip: {
        "file": _about(f"Video file, {_RUN_FOLDER}."),
        "from_s": _about("Second of the video that the scene starts with.", minimum=0),
        "lut": _about(f"Color look as a .cube file, {_RUN_FOLDER}."),
        "grade": _about("Color corrections of the clip, such as the ones that reels match writes."),
        "reframe": _about(f"File with the path for the fit follow, {_RUN_FOLDER}."),
        "focus": _about(
            "Camera over the clip: points [second of the video, x, y, zoom] or the path of a JSON click log.",
            type=["string", "array"],
        ),
        "speed": _about(
            "Playback speed: a number, or points [second of the scene, speed] of a ramp. "
            "The sound is silent while the speed changes.",
            type=["number", "array"],
            minimum=0.1,
            maximum=8,
        ),
        "hold": _about(
            "Seconds at the end of the scene that keep one picture, without the sound of the video.", minimum=0
        ),
        "crop": _about(
            "Only part of the picture that is used, as [x, y, width, height] in px of the video, "
            "such as reels bars finds it."
        ),
        "boomerang": _about(
            "Seconds of the video that play forward, backward and again until the scene ends. Needs volume 0.",
            type="number",
            minimum=0.2,
            maximum=3,
        ),
        "fit": _about(
            "How the video fills the frame.",
            _choice(
                dict(
                    zip(
                        CLIP_FITS,
                        (
                            "fills the frame and cuts the rest",
                            "shows the whole picture",
                            "fills the frame and keeps the path of reframe in view",
                        ),
                        strict=True,
                    )
                )
            ),
        ),
        "volume": _about("Volume of its sound, from 0 (no sound) to 1 (full).", minimum=0, maximum=1),
        "stabilize": _about(
            "Takes the shake of the hand out: true, or a strength from 0 (not at all) to 1.",
            type=["boolean", "number"],
            minimum=0,
            maximum=1,
        ),
        "fill": _about(
            "What fills the space around the video, only with the fit contain. Without it the background of the film.",
            enum=list(FILLS),
        ),
        "fill_color": _about(
            "Color of the fill, or of the top of its gradient, as #RRGGBB or a brand color. "
            "Without it a color of the brand.",
            _COLOR,
        ),
        "fill_end_color": _about(
            "Color at the bottom of the gradient as #RRGGBB or a brand color. Without it a color of the brand.",
            _COLOR,
        ),
        "fill_image": _about(f"Picture behind the video, {_RUN_FOLDER}."),
        "y": _about("Top of the video in px, only with the fit contain. Without it the video is in the middle.", _DOWN),
    },
    Audio: {
        "file": _about(f"Sound file, {_RUN_FOLDER}."),
        "start_s": _about("Second of the sound that the film starts with.", minimum=0),
        "volume": _about("Volume, above 0 and at most 1 (full).", exclusiveMinimum=0, maximum=1),
        "fade_in_s": _about("Seconds from silence to full sound at the start.", minimum=0),
        "fade_out_s": _about("Seconds from full sound to silence at the end.", minimum=0),
        "fit": _about("Make music last as long as the film. Not for a voice or tracks.", enum=["", *MUSIC_FITS]),
    },
    SoundTrack: {
        "role": _about("What the sound is. The music gets quieter under a voice.", enum=list(TRACK_ROLES)),
        "at": _about("Second of the film when the sound starts, or seconds after the start of scene."),
        "scene": _about("Name of the scene that the sound follows. Then at counts from its start."),
    },
    Captions: {
        "file": _about(f"captions.json of the project, {_RUN_FOLDER}.", _ending("json")),
        "size": _about("Font size in px or a brand size such as brand.headline.", _TEXT_SIZE),
        "color": _about("Text color as #RRGGBB or a brand color such as brand.paper.", _COLOR),
        "y": _about("Top of the first line in px.", _DOWN),
        "font": _about(f"Font file of the captions, {_RUN_FOLDER}, or a brand font. Without it the font of the film."),
        "box_color": _about("Color of a box behind each line, as #RRGGBB or a brand color.", _COLOR),
        "ratios": _about("Size and height of the captions in another shape, such as 1:1."),
    },
    CaptionFile: {
        "captions": _about("Captions in the order of time."),
        "speakers": _about("How the captions of each speaker look, by the name of the speaker."),
    },
    Speaker: {
        "color": _about("Text color of this speaker as #RRGGBB.", _COLOR),
        "side": _about("Side of the frame where the captions of this speaker stand.", enum=list(SIDES)),
    },
    Caption: {
        "start": _about("Start in seconds.", minimum=0),
        "end": _about("End in seconds, later than start.", exclusiveMinimum=0),
        "text": _about(r"Text of the caption. \n starts a new line.", _NOT_EMPTY),
        "words": _about("Every word of the text with its start, for captions that follow the voice."),
        "speaker": _about("Who says it. A name of speakers gives the color and the side."),
        "kind": _about("What the caption holds. A sound is written in square brackets.", enum=list(KINDS)),
    },
    Word: {
        "text": _about("The word as it stands in the text.", minLength=1),
        "start": _about("Start in seconds, inside the caption.", minimum=0),
    },
    TimelineFile: {
        "parts": _about(
            'Parts of the film one after another, such as ["price", 0.4, {"overlap": 0.2}].',
            items={
                "type": "array",
                "minItems": 2,
                "maxItems": 3,
                "items": [
                    _about("Name of the part.", type="string", minLength=1),
                    _about("Length in seconds.", type="number", exclusiveMinimum=0),
                    {
                        "type": "object",
                        "properties": {
                            "overlap": _about("Seconds that it starts before the end of the last part.", _SECONDS),
                            "gap": _about("Seconds of pause before it.", _SECONDS),
                        },
                        "additionalProperties": False,
                    },
                ],
            },
        )
    },
}

for _position, _whole, _names in (
    (Position, TextBlock, ("size", "y", "place", "align", "line_height")),
    (ScenePosition, Scene, ("boxes", "logo", "images")),
    (CaptionPosition, Captions, ("size", "y")),
):
    FIELDS[_position] = {name: FIELDS[_whole][name] for name in _names}

OBJECTS: dict[type, Schema] = {
    Scene: {"anyOf": [{"required": [name]} for name in ("text", "texts", "clip")]},
    Background: {"anyOf": [{"required": [name]} for name in ("gradient", "picture", "clip")]},
    FilmSpec: {
        "required": ["duration_s"],
        "if": {"required": ["composition"], "properties": {"composition": {"type": "string", "minLength": 1}}},
        "else": {
            "required": ["size", "background", "font", "scenes"],
            "properties": {"scenes": {"minItems": 1}},
        },
    },
}
"""Rules for a whole object: a text that a scene needs, and the fields that a film without a composition needs."""
