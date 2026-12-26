from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from math import inf
from pathlib import Path
from typing import Any

from reelskit.delivery.video_input import picture_input, video_input
from reelskit.film.clip_camera import Camera
from reelskit.film.clip_chain import HDR_TRANSFERS, ClipChain, to_bt709
from reelskit.film.clip_fill import Fill, background, blur_size, on_background
from reelskit.film.clip_guide import guide_problems
from reelskit.film.clip_layout import place_problems
from reelskit.film.clip_pointer import Pointer
from reelskit.film.clip_window import MIDDLE, SlotView, slot_views
from reelskit.film.picture import picture_size
from reelskit.film.screen_zoom import FRAME_SHIFT, Clock, Recording
from reelskit.film.soundtrack import SAMPLE_RATE, Track, prepare, save_sound
from reelskit.film.spec import PICTURE_TYPES, Audio, Clip, FilmSpec, GuidedClip, PlacedLayout, Scene
from reelskit.sound.in_place import IN_PLACE
from reelskit.standards import HD_MIN_WIDTH, SD_MAX_LINES

WIDE_PRIMARIES = frozenset({"bt2020", "smpte431", "smpte432"})
COLOR_FILTERS = ("zscale", "tonemap")
PROGRAMS = ("ffmpeg", "ffprobe")
SEEK_MARGIN_S = 1.0
MEASURABLE_S = 0.5
_UNSTATED = frozenset({"unknown", "unspecified", "reserved"})
_ENTRIES = (
    "stream=codec_type,width,height,color_space,color_transfer,color_primaries,start_time,duration"
    ",sample_aspect_ratio:stream_disposition=attached_pic:stream_side_data=rotation:format=start_time,duration"
)


@dataclass(frozen=True, slots=True)
class Source:
    """Facts about a video file. A color tag is None when the file does not state it.

    ``shape`` is the width of the shown picture divided by its height, also of a video that a phone recorded lying.
    """

    file: Path
    size: tuple[int, int]
    duration: float
    matrix: str | None = None
    primaries: str | None = None
    transfer: str | None = None
    has_sound: bool = False
    shape: float = 1

    @property
    def is_hdr(self) -> bool:
        return self.transfer in HDR_TRANSFERS

    @property
    def has_wide_colors(self) -> bool:
        return self.is_hdr or self.primaries in WIDE_PRIMARIES


@dataclass(frozen=True, slots=True)
class Part:
    """The part of a video that one scene shows, with the frames of the film that it fills.

    A clip in a layout has its ``view``, and the first of them also brings the ``fill`` behind the slots. The ``camera``
    belongs to a clip with the fit ``zoom`` or ``follow``, and the ``pointer`` only to one with ``zoom``.
    """

    clip: Clip
    source: Source
    frames: range
    view: SlotView | None = None
    fill: Fill | None = None
    camera: Camera | None = None
    pointer: Pointer | None = None


def _is_picture(file: Path) -> bool:
    return file.suffix.lower() in PICTURE_TYPES


def _input(file: Path) -> list[str]:
    return picture_input(file) if _is_picture(file) else video_input(file)


def _damaged(file: Path) -> ValueError:
    kind = "picture" if _is_picture(file) else "video"
    return ValueError(f"cannot read {file.name}, it is damaged, not fully copied or not a {kind}")


def _ask(file: Path, *arguments: str) -> str:
    command = ["ffprobe", "-v", "error", *arguments, *_input(file)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        raise _damaged(file)
    return result.stdout


def _last_moment(file: Path) -> float:
    """Return the time of the last frame. Browsers record WebM files that do not store their length."""
    lines = _ask(file, "-select_streams", "V:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0").split()
    return max((float(line.strip(",")) for line in lines if line[0].isdigit()), default=0)


def _duration(file: Path, picture: dict[str, Any], container: dict[str, Any]) -> float:
    """Return how long the picture lasts after the start of the file, because the sound can be longer."""
    start = float(container.get("start_time", 0))
    if "duration" in picture:
        return float(picture.get("start_time", start)) + float(picture["duration"]) - start
    return float(container["duration"]) if "duration" in container else _last_moment(file) - start


def _shape(file: Path, picture: dict[str, Any]) -> float:
    """Return the shape of the shown picture. A phone stores a turned picture, and some files stretched pixels."""
    if _is_picture(file) and (size := picture_size(file)):
        return size[0] / size[1]
    across, down = picture.get("sample_aspect_ratio", "1:1").split(":")
    pixel = int(across) / int(down) if int(across) and int(down) else 1.0
    shape: float = picture["width"] / picture["height"] * pixel
    turned = any(round(data.get("rotation", 0)) % 180 for data in picture.get("side_data_list", ()))
    return 1 / shape if turned else shape


def _stated(tag: str | None) -> str | None:
    return None if tag in _UNSTATED else tag


def read_source(file: Path) -> Source:
    answer = json.loads(_ask(file, "-show_entries", _ENTRIES, "-of", "json"))
    streams = answer["streams"]
    pictures = [item for item in streams if item["codec_type"] == "video" and not item["disposition"]["attached_pic"]]
    if not pictures:
        raise ValueError(f"{file.name} has no picture, it is not a video")
    picture = pictures[0]
    if not picture["width"] or not picture["height"]:
        raise _damaged(file)
    return Source(
        file,
        size=(picture["width"], picture["height"]),
        duration=inf if _is_picture(file) else _duration(file, picture, answer["format"]),
        matrix=_stated(picture.get("color_space")),
        primaries=_stated(picture.get("color_primaries")),
        transfer=_stated(picture.get("color_transfer")),
        has_sound=any(item["codec_type"] == "audio" for item in streams),
        shape=_shape(file, picture),
    )


def _views(scene: Scene, spec: FilmSpec) -> Sequence[SlotView | None]:
    """Return the view of every clip of a scene. A clip without a layout has none."""
    if not isinstance(scene.layout, PlacedLayout):
        return [None] * len(scene.clips)
    return slot_views(scene.layout, scene.layout.stages, spec.size, scene.frames(spec.fps).start, spec.fps)


def _parts(spec: FilmSpec, sources: Sequence[Source]) -> list[Part]:
    """Join every clip of the film with its file. A slot with the fit ``contain`` takes the shape of its picture."""
    shots = [
        (scene.frames(spec.fps), *shot)
        for scene in spec.scenes
        for shot in zip(scene.clips, _views(scene, spec), scene.fills, strict=True)
    ]
    parts: list[Part] = []
    for (frames, clip, view, fill), source in zip(shots, sources, strict=True):
        shown = view.fitted(source.shape) if view and clip.fit == "contain" else view
        guide = _guide(clip, source, len(frames), spec.fps) if isinstance(clip, GuidedClip) else (None, None)
        parts.append(Part(clip, source, frames, shown, fill if view and fill.fill else None, *guide))
    return parts


def _guide(clip: GuidedClip, source: Source, count: int, fps: int) -> tuple[Camera, Pointer | None]:
    clock, camera = Clock(clip.from_s, fps), clip.guide.camera
    if not isinstance(clip.guide, Recording):
        return camera(clock, count), None
    pointer = clip.guide.pointer(_upright(source), clock, count, clip.ring_color, clip.cursor_scale)
    return camera(clock, count), pointer


def _upright(source: Source) -> tuple[int, int]:
    """Return the size of the picture as the filters get it. ffmpeg turns the video of a phone before them."""
    width, height = source.size
    return (height, width) if (width > height) != (source.shape > 1) else (width, height)


def read_parts(spec: FilmSpec, root: Path) -> list[Part]:
    """Read the video of every scene with a clip or a layout."""
    clips = [clip for scene in spec.scenes for clip in scene.clips]
    if clips and shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe was not found in PATH, a film with clips needs it")
    return _parts(spec, [read_source((root / clip.file).resolve()) for clip in clips])


def scaled(parts: Sequence[Part], spec: FilmSpec) -> list[Part]:
    """Return the parts with the clips of the scaled film, whose places fit its size."""
    return _parts(spec, [part.source for part in parts])


def masks(parts: Sequence[Part]) -> dict[str, bytes]:
    """Return the pictures by file name that cut the clips of a layout to their slots, and those of the pointers."""
    files = [part.view.masks(number) for number, part in enumerate(parts) if part.view]
    files += [part.pointer.files(number) for number, part in enumerate(parts) if part.pointer]
    return dict(item for found in files for item in found.items())


def opened_at(second: float) -> float:
    """Return where reading of a part starts, a moment before this second or at the beginning.

    After a jump to a key frame some files cannot show the pictures just before it. AVI files need no jump near 0.
    """
    return second - SEEK_MARGIN_S if second > 2 * SEEK_MARGIN_S else 0


def inputs(parts: Sequence[Part]) -> list[str]:
    """Open each video a moment before its part. The files stay in their places, because a filter cannot open them."""
    arguments: list[str] = []
    for part in parts:
        if start := opened_at(part.clip.from_s):
            arguments += ["-noaccurate_seek", "-ss", f"{start:.6f}"]
        arguments += _input(part.source.file)
    return arguments


def _frame_rate(part: Part, fps: int) -> list[str]:
    """Pick the picture of every film frame.

    The shift by a fifth of a frame keeps the choice of pictures even where a file rounds its times, as MKV does.
    """
    shift = FRAME_SHIFT / fps - (part.clip.from_s - opened_at(part.clip.from_s))
    return [f"setpts=PTS{shift:+.6f}/TB", f"fps={fps}:start_time=0"]


def _held(frames: range) -> list[str]:
    """Fill every frame of the scene, and hold the last picture when the video ends a moment too early."""
    return ["tpad=stop=-1:stop_mode=clone", f"trim=end_frame={len(frames)}"]


def _place(part: Part) -> list[str]:
    """Move a clip to its scene. The clip of a layout already fills it, because its slot can move in every frame."""
    filled = [] if part.view else ["format=rgb24", *_held(part.frames)]
    return [*filled, f"setpts=PTS+{part.frames.start}"]


def _color_tags(source: Source) -> list[str]:
    """Add the tags that a file leaves out, as players do: BT.2020 for HDR, BT.601 for a small picture, else BT.709."""
    wide = source.is_hdr or source.primaries == "bt2020"
    lines, width = sorted(source.size)
    small = lines <= SD_MAX_LINES and width < HD_MIN_WIDTH
    guesses = (
        ("colorspace", source.matrix, "bt2020nc" if wide else "smpte170m" if small else "bt709"),
        ("color_primaries", source.primaries, "bt2020" if wide else "bt709"),
        ("color_trc", source.transfer, "bt709"),
    )
    missing = [f"{name}={guess}" for name, tag, guess in guesses if tag is None]
    return [f"setparams={':'.join(missing)}"] if missing else []


def _fit(fit: str, size: tuple[int, int], focus: tuple[float, float] | None = None) -> list[str]:
    """Scale to the whole frame and cut off the rest far from the focus, or show the whole picture inside the frame."""
    width, height = size
    side = "max" if fit == "cover" else "min"
    scaled = f"w={side}({width}\\,round({height}*dar)):h={side}({height}\\,round({width}/dar))"
    scale = f"scale={scaled}:flags=bicubic+accurate_rnd+full_chroma_int"
    if fit != "cover":
        return [scale]
    corner = f":x=clip({focus[0]:g}*iw-ow/2\\,0\\,iw-ow):y=clip({focus[1]:g}*ih-oh/2\\,0\\,ih-oh)" if focus else ""
    return [scale, f"crop={width}:{height}{corner}"]


def _filled(clip: Clip, size: tuple[int, int], fps: int, number: int) -> list[str]:
    """Scale the clip into the place below its ``y``, and put it on its background when it has a ``fill``."""
    picture = _fit(clip.fit, (size[0], size[1] - (clip.y or 0)), clip.focus)
    if clip.fill is None:
        return picture
    cover = _fit("cover", blur_size(size) if clip.fill == "blur" else size)
    return [on_background(clip, picture, background(clip, cover, size, fps, number), number)]


def _slotted(part: Part, view: SlotView, size: tuple[int, int], fps: int, number: int) -> list[str]:
    """Cut the clip to its slot. The first clip of a layout can also bring the background of all slots.

    A camera has already brought its view to the top left corner of the picture.
    """
    drawn = part.pointer.filters(number) if part.pointer else []
    drawn += part.camera.filters(view, part.source.shape) if part.camera else []
    picture = [*drawn, view.filters((0, 0) if part.camera else part.clip.focus or MIDDLE, fps, number)]
    if part.fill is None:
        return [*_held(part.frames), *picture]
    cover = _fit("cover", blur_size(size) if part.fill.fill == "blur" else size)
    left, top, *_ = view.outline
    behind = background(part.fill, cover, size, fps, number)
    return [*_held(part.frames), on_background(part.fill, picture, behind, number, f"x={left}:y={top}")]


def _treatment(part: Part, size: tuple[int, int], fps: int, number: int) -> ClipChain:
    source = part.source
    conversion = to_bt709(is_hdr=source.is_hdr) if source.has_wide_colors else []
    return ClipChain(
        frame_rate=_frame_rate(part, fps),
        colors=[*_color_tags(source), *conversion],
        fit=_slotted(part, part.view, size, fps, number) if part.view else _filled(part.clip, size, fps, number),
    )


def chains(parts: Sequence[Part], first_input: int, size: tuple[int, int], fps: int) -> list[str]:
    """Return the filters that turn each video into RGB pictures at the size, frame rate and time of its scene."""
    return [
        f"[{first_input + index}:V:0]{_treatment(part, size, fps, index)},{','.join(_place(part))}[clip{index}]"
        for index, part in enumerate(parts)
    ]


def _corner(part: Part) -> str:
    """Return where the picture of a part goes. A filled one is already as large as the frame."""
    if part.view and part.fill is None:
        left, top, *_ = part.view.outline
        return f"x={left}:y={top}"
    return f"x=(W-w)/2:y={'0' if part.fill or part.clip.fill else part.clip.top}"


def layers(parts: Sequence[Part]) -> list[str]:
    """Return the filters that paint the videos in the frame."""
    return [f"[clip{index}]overlay={_corner(part)}:eof_action=pass:format=rgb" for index, part in enumerate(parts)]


def _sound_track(part: Part, fps: int, lufs: float, out: Path) -> Track:
    """Cut the sound of a clip, bring it to the target and move it to the start of its scene.

    Loudness is measured in blocks of 0.4 s, so the sound of a shorter scene is filled up with silence.
    """
    length = len(part.frames) / fps
    whole = max(length, MEASURABLE_S)
    filters = f"{IN_PLACE},aformat=channel_layouts=stereo,apad=whole_dur={whole:.6f}"
    cut = ["-ss", f"{part.clip.from_s:.6f}", "-t", f"{length:.6f}", *video_input(part.source.file)]
    save_sound([*cut, "-map", "0:a:0", "-af", filters], out)
    try:
        track = prepare(Audio(out.name, volume=part.clip.volume), out.parent, whole, lufs)
    except ValueError as error:
        raise ValueError(f"the used part of {part.source.file.name} is silent, set its volume to 0") from error
    return Track(track.file, f"{track.filters},adelay={round(part.frames.start / fps * SAMPLE_RATE)}S:all=1")


def sound_tracks(parts: Sequence[Part], fps: int, lufs: float, folder: Path) -> list[Track]:
    """Prepare the sound of every clip that is not muted. The volume lowers it below the target."""
    audible = [part for part in parts if part.clip.volume and part.frames]
    return [_sound_track(part, fps, lufs, folder / f"clip{index}.wav") for index, part in enumerate(audible)]


def _missing_programs() -> list[str]:
    return [name for name in PROGRAMS if shutil.which(name) is None]


def _missing_filters() -> list[str]:
    command = ["ffmpeg", "-hide_banner", "-filters"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return [name for name in COLOR_FILTERS if f" {name} " not in result.stdout]


def _source_problems(scene: Scene, clip: Clip, source: Source, fps: int) -> list[str]:
    """Compare a scene with its video. One frame may be missing, because a file rarely ends at a full second."""
    problems: list[str] = []
    length, left = scene.end - scene.start, max(source.duration - clip.from_s, 0)
    if round((length - left) * fps, 6) > 1:
        problems.append(
            f"the clip {clip.file} is shorter than its scene: {left:.2f} s are left after from_s {clip.from_s:g}, "
            f"the scene lasts {length:g} s. Shorten the scene, lower from_s or use a longer clip"
        )
    if clip.volume and not source.has_sound:
        problems.append(f"the clip {clip.file} has no sound, set its volume to 0")
    if source.has_wide_colors and (missing := _missing_filters()):
        problems.append(
            f"the clip {clip.file} has HDR or wide colors, and this ffmpeg has no {' and '.join(missing)} to convert "
            "them. Install a full build of ffmpeg or save the clip with BT.709 colors"
        )
    return problems


def _file_problems(scene: Scene, clip: Clip, root: Path, fps: int, *, can_read: bool) -> list[str]:
    file = root / clip.file
    if not file.is_file():
        folder = "photos" if clip.is_picture else "video"
        return [f"missing clip file: {clip.file} (put it in work/assets/{folder})"]
    try:
        if not can_read:
            return guide_problems(clip, inf)
        source = read_source(file)
        return [*_source_problems(scene, clip, source, fps), *guide_problems(clip, source.duration)]
    except ValueError as error:
        return [str(error)]


def clip_problems(spec: FilmSpec, root: Path) -> list[str]:
    """Return what stops a clip from filling its scene. Without ffmpeg only the presence of the files is checked."""
    problems: list[str] = []
    can_read = not _missing_programs()
    for index, scene in enumerate(spec.scenes, start=1):
        name = f"scene {index}"
        for number, clip in enumerate(scene.clips, start=1):
            owner = f"{name}, slot {number}" if len(scene.clips) > 1 else name
            found = _file_problems(scene, clip, root, spec.fps, can_read=can_read)
            problems += [f"{owner}: {problem}" for problem in found]
        if fill := scene.layout or scene.clip:
            problems += [f"{name}: {problem}" for problem in fill.problems(root, spec.size[1])]
        if isinstance(scene.layout, PlacedLayout):
            found = place_problems(scene.layout.stages, spec.size, scene.layout.shadow)
            problems += [f"{name}: {problem}" for problem in found]
    return problems


def clip_notes(spec: FilmSpec) -> list[str]:
    """Say what ``clip_problems`` could not check."""
    missing = _missing_programs() if any(scene.clips for scene in spec.scenes) else []
    if not missing:
        return []
    return [f"{' and '.join(missing)} not found in PATH, so the length, sound and colors of the clips were not checked"]
