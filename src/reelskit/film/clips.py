from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from reelskit import progress
from reelskit.delivery.video_input import is_turned, video_input
from reelskit.film.clip_chain import HDR_TRANSFERS, ClipChain, to_bt709
from reelskit.film.clip_look import Look, look_at, look_problems, lut_problems
from reelskit.film.clip_speed import Pace, read_pace, sound_graph, speed_steps
from reelskit.film.light_copy import Used, light_copies, seek
from reelskit.film.soundtrack import SAMPLE_RATE, Track, prepare, save_sound
from reelskit.film.spec import Audio, Clip, FilmSpec, Scene
from reelskit.film.stabilize import FILTERS, Plan, Shot, steady, strength, transform, without_filters
from reelskit.sound.in_place import IN_PLACE
from reelskit.standards import HD_MIN_WIDTH, SD_MAX_LINES

WIDE_PRIMARIES = frozenset({"bt2020", "smpte431", "smpte432"})
COLOR_FILTERS = ("zscale", "tonemap")
PROGRAMS = ("ffmpeg", "ffprobe")
SEEK_MARGIN_S = 1.0
FRAME_SHIFT = 0.2
MEASURABLE_S = 0.5
_UNSTATED = frozenset({"unknown", "unspecified", "reserved"})
_ENTRIES = (
    "stream=codec_type,width,height,color_space,color_transfer,color_primaries,start_time,duration"
    ":stream_disposition=attached_pic:stream_side_data=rotation:format=start_time,duration"
)


@dataclass(frozen=True, slots=True)
class Source:
    """Facts about a video file. A color tag is None when the file does not state it.

    ``size`` is the stored one, and a ``turned`` picture is shown upright. ``start`` is the time stamp of its beginning.
    """

    file: Path
    size: tuple[int, int]
    duration: float
    matrix: str | None = None
    primaries: str | None = None
    transfer: str | None = None
    has_sound: bool = False
    turned: bool = False
    start: float = 0.0

    @property
    def upright_size(self) -> tuple[int, int]:
        return self.size[::-1] if self.turned else self.size

    @property
    def is_hdr(self) -> bool:
        return self.transfer in HDR_TRANSFERS

    @property
    def has_wide_colors(self) -> bool:
        return self.is_hdr or self.primaries in WIDE_PRIMARIES


@dataclass(frozen=True, slots=True)
class Part:
    """The part of a video that one scene shows, with the frames of the film that it fills.

    ``plan`` moves the pictures against the shake, ``pace`` is there for a clip with its own speed, and ``look`` changes
    the colors. A preview reads the pictures of a heavy clip from its ``light`` copy.
    """

    clip: Clip
    source: Source
    frames: range
    plan: Plan | None = None
    pace: Pace | None = None
    look: Look = field(default_factory=Look)
    light: Path | None = None


def _ask(file: Path, *arguments: str) -> str:
    command = ["ffprobe", "-v", "error", *arguments, *video_input(file)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode != 0:
        raise ValueError(f"cannot read {file.name}, it is damaged, not fully copied or not a video")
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


def _stated(tag: str | None) -> str | None:
    return None if tag in _UNSTATED else tag


def read_source(file: Path) -> Source:
    answer = json.loads(_ask(file, "-show_entries", _ENTRIES, "-of", "json"))
    streams = answer["streams"]
    pictures = [item for item in streams if item["codec_type"] == "video" and not item["disposition"]["attached_pic"]]
    if not pictures:
        raise ValueError(f"{file.name} has no picture, it is not a video")
    picture = pictures[0]
    return Source(
        file,
        size=(picture["width"], picture["height"]),
        duration=_duration(file, picture, answer["format"]),
        matrix=_stated(picture.get("color_space")),
        primaries=_stated(picture.get("color_primaries")),
        transfer=_stated(picture.get("color_transfer")),
        has_sound=any(item["codec_type"] == "audio" for item in streams),
        turned=is_turned(picture),
        start=float(answer["format"].get("start_time", 0)),
    )


def _part(spec: FilmSpec, clip: Clip, frames: range, root: Path) -> Part:
    source = read_source((root / clip.file).resolve())
    pace = read_pace(clip.ramp, source.file, spec.fps, len(frames) / spec.fps)
    return Part(clip, source, frames, pace=pace, look=look_at(source.file, root, spec.corrections, spec.lut_of(clip)))


def read_parts(spec: FilmSpec, root: Path) -> list[Part]:
    """Read the video of every scene with a clip."""
    parts = [(scene.clip, scene.frames(spec.fps)) for scene in spec.scenes if scene.clip is not None]
    if parts and shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe was not found in PATH, a film with clips needs it")
    return [_part(spec, clip, frames, root) for clip, frames in parts]


def _opened_at(clip: Clip) -> float:
    """Return where reading starts, a moment early or at the beginning.

    After a jump to a key frame some files cannot show the pictures just before it. AVI files need no jump near 0.
    """
    return clip.from_s - SEEK_MARGIN_S if clip.from_s > 2 * SEEK_MARGIN_S else 0


def inputs(parts: Sequence[Part]) -> list[str]:
    """Open each video a moment before its part. The files stay in their places, because a filter cannot open them."""
    arguments: list[str] = []
    for part in parts:
        start = _opened_at(part.clip)
        if part.light:
            arguments += seek(part.source.start + start)
        elif start:
            arguments += ["-noaccurate_seek", "-ss", f"{start:.6f}"]
        arguments += video_input(part.light or part.source.file)
    return arguments


def _frame_rate(part: Part, fps: int) -> list[str]:
    """Pick the picture of every film frame, or every picture of the file for a clip with its own speed.

    The shift by a fifth of a frame keeps the choice of pictures even where a file rounds its times, as MKV does.
    """
    rate = part.pace.rate if part.pace else fps
    shift = FRAME_SHIFT / rate - (part.clip.from_s - _opened_at(part.clip))
    return [f"setpts=PTS{shift:+.6f}/TB", f"fps={rate}:start_time=0"]


def _run(arguments: list[str], folder: Path) -> None:
    command = ["ffmpeg", "-y", "-v", "error", *arguments]
    result = subprocess.run(
        command, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-400:]}")


def _steadied(part: Part, root: Path, fps: int) -> Part:
    asked = strength(part.clip.stabilize)
    if not asked or not part.frames:
        return part
    progress.start("stabilizing")
    source, count = part.source, len(part.frames)
    pictures = part.pace.pictures(count) if part.pace else count
    per_second = pictures / count * fps
    shot = Shot(source.file, inputs([part]), _frame_rate(part, fps), source.upright_size, pictures, per_second)
    return replace(part, plan=steady(shot, asked, root, _run))


def steadied(parts: Sequence[Part], root: Path, fps: int) -> list[Part]:
    """Plan a calm path for every clip that asks for it."""
    return [_steadied(part, root, fps) for part in parts]


def _used(part: Part, fps: int) -> Used:
    source, clip = part.source, part.clip
    last = clip.from_s + clip.ramp.position(len(part.frames) / fps)
    return Used(source.file, min(source.size), source.start, _opened_at(clip), last)


def _make_copy(arguments: list[str], folder: Path) -> None:
    progress.start("light copies")
    _run(arguments, folder)


def lightened(parts: Sequence[Part], root: Path, fps: int) -> list[Part]:
    """Let a preview read the pictures of every heavy clip from its light copy.

    The plan for a calm path is made before that from the clip itself, so the film shows the same path.
    """
    used = [_used(part, fps) for part in parts]
    copies = light_copies(used, root, _make_copy)
    return [
        replace(part, light=copies[one], plan=part.plan and part.plan.scaled(one.shrinking)) if one in copies else part
        for part, one in zip(parts, used, strict=True)
    ]


def _moves_file(number: int) -> str:
    return f"clip{number}.trf"


def _lut_file(number: int) -> str:
    return f"clip{number}.cube"


def save_files(parts: Sequence[Part], folder: Path) -> None:
    """Write the planned moves and the LUTs into the folder where ffmpeg runs."""
    for number, part in enumerate(parts):
        if part.plan is not None:
            part.plan.save(folder / _moves_file(number))
        part.look.save(folder / _lut_file(number))


def _place(frames: range) -> list[str]:
    """Fill every frame of the scene, and hold the last picture when the video ends a moment too early."""
    return [
        "format=rgb24",
        "tpad=stop=-1:stop_mode=clone",
        f"trim=end_frame={len(frames)}",
        f"setpts=PTS+{frames.start}",
    ]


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


def _colors(source: Source) -> list[str]:
    conversion = to_bt709(is_hdr=source.is_hdr) if source.has_wide_colors else []
    return [*_color_tags(source), *conversion]


def _fit(fit: str, size: tuple[int, int]) -> list[str]:
    """Scale to the whole frame and cut off the rest, or show the whole picture inside the frame."""
    width, height = size
    side = "max" if fit == "cover" else "min"
    scaled = f"w={side}({width}\\,round({height}*dar)):h={side}({height}\\,round({width}/dar))"
    scale = f"scale={scaled}:flags=bicubic+accurate_rnd+full_chroma_int"
    return [scale, f"crop={width}:{height}"] if fit == "cover" else [scale]


def still_filters(source: Source, size: tuple[int, int]) -> str:
    """Return the filters for one whole picture inside the size, in the colors that the look of a clip gets."""
    return ",".join([*_colors(source), *_fit("contain", size), "setsar=1", "format=rgb24"])


def _treatment(part: Part, size: tuple[int, int], fps: int, number: int) -> ClipChain:
    source, fit = part.source, _fit(part.clip.fit, size)
    is_stabilized = part.plan is not None
    pictures, speed = speed_steps(part.pace, _frame_rate(part, fps), fit[0], is_stabilized=is_stabilized)
    return ClipChain(
        frame_rate=pictures,
        colors=_colors(source),
        stabilize=transform(_moves_file(number)) if is_stabilized else (),
        speed=speed,
        look=part.look.steps(_lut_file(number)),
        fit=fit,
    )


def chains(parts: Sequence[Part], first_input: int, size: tuple[int, int], fps: int) -> list[str]:
    """Return the filters that turn each video into RGB pictures at the size, frame rate and time of its scene."""
    return [
        f"[{first_input + index}:V:0]{_treatment(part, size, fps, index)},{','.join(_place(part.frames))}[clip{index}]"
        for index, part in enumerate(parts)
    ]


def layers(parts: Sequence[Part]) -> list[str]:
    """Return the filters that paint the videos in the middle of the frame."""
    return [f"[clip{index}]overlay=x=(W-w)/2:y=(H-h)/2:eof_action=pass:format=rgb" for index, _ in enumerate(parts)]


def _sound_track(part: Part, fps: int, lufs: float, out: Path) -> Track:
    """Cut the sound of a clip, bring it to the target and move it to the start of its scene.

    Loudness is measured in blocks of 0.4 s, so the sound of a shorter scene is filled up with silence.
    """
    length, ramp = len(part.frames) / fps, part.clip.ramp
    whole = max(length, MEASURABLE_S)
    speed = f",{sound_graph(ramp, length, SAMPLE_RATE)}" if part.pace else ""
    filters = f"[0:a:0]{IN_PLACE},aformat=channel_layouts=stereo{speed},apad=whole_dur={whole:.6f}"
    cut = ["-ss", f"{part.clip.from_s:.6f}", "-t", f"{ramp.position(length):.6f}", *video_input(part.source.file)]
    save_sound([*cut, "-filter_complex", filters], out)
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


def _missing_filters(names: Sequence[str]) -> list[str]:
    command = ["ffmpeg", "-hide_banner", "-filters"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return [name for name in names if f" {name} " not in result.stdout]


def _source_problems(scene: Scene, clip: Clip, source: Source, fps: int) -> list[str]:
    """Compare a scene with its video. One frame may be missing, because a file rarely ends at a full second."""
    problems: list[str] = []
    length, left, ramp = scene.end - scene.start, max(source.duration - clip.from_s, 0), clip.ramp
    if round((length - ramp.moment(left)) * fps, 6) > 1:
        lasts = f"the scene lasts {length:g} s"
        if not ramp.is_normal:
            lasts += f" and shows {ramp.position(length):.2f} s of it at this speed"
        problems.append(
            f"the clip {clip.file} is shorter than its scene: {left:.2f} s are left after from_s {clip.from_s:g}, "
            f"{lasts}. Shorten the scene, lower from_s or use a longer clip"
        )
    if clip.volume and not source.has_sound:
        problems.append(f"the clip {clip.file} has no sound, set its volume to 0")
    elif clip.volume and not ramp.even_parts(length):
        problems.append(
            f"the clip {clip.file} has no sound, because its speed changes during the whole scene. "
            "Set its volume to 0 or keep one speed for a part of the scene"
        )
    if source.has_wide_colors and (missing := _missing_filters(COLOR_FILTERS)):
        problems.append(
            f"the clip {clip.file} has HDR or wide colors, and this ffmpeg has no {' and '.join(missing)} to convert "
            "them. Install a full build of ffmpeg or save the clip with BT.709 colors"
        )
    if strength(clip.stabilize) and (missing := _missing_filters(FILTERS)):
        problems.append(without_filters(f"the clip {clip.file}", missing))
    return problems


def clip_problems(spec: FilmSpec, root: Path) -> list[str]:
    """Return what stops a clip from filling its scene. Without ffmpeg only the presence of the files is checked."""
    problems = look_problems(root, spec.corrections, spec.lut)
    can_read = not _missing_programs()
    for index, scene in enumerate(spec.scenes, start=1):
        if scene.clip is None:
            continue
        found: list[str] = []
        file = root / scene.clip.file
        if not file.is_file():
            found = [f"missing clip file: {scene.clip.file} (put it in work/assets/video)"]
        elif can_read:
            try:
                found = _source_problems(scene, scene.clip, read_source(file), spec.fps)
            except ValueError as error:
                found = [str(error)]
        found += lut_problems(root, scene.clip.lut)
        problems += [f"scene {index}: {problem}" for problem in found]
    return problems


def speed_notes(spec: FilmSpec, root: Path) -> list[str]:
    """Name the clips that are too slow for their number of pictures."""
    notes: list[str] = []
    for index, scene in enumerate(() if _missing_programs() else spec.scenes, start=1):
        if scene.clip is None:
            continue
        pace = read_pace(scene.clip.ramp, root / scene.clip.file, spec.fps, scene.end - scene.start)
        if pace is not None and pace.lacks_pictures:
            notes.append(f"scene {index}: {scene.clip.file}: {pace.shortage()}")
    return notes


def clip_notes(spec: FilmSpec) -> list[str]:
    """Say what ``clip_problems`` could not check."""
    missing = _missing_programs() if any(scene.clip for scene in spec.scenes) else []
    if not missing:
        return []
    return [f"{' and '.join(missing)} not found in PATH, so the length, sound and colors of the clips were not checked"]
