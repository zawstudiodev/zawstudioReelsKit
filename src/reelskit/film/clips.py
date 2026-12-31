from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from reelskit import progress
from reelskit.delivery.video_input import is_turned, video_input
from reelskit.film.background import FILM
from reelskit.film.clip_chain import COLOR_ENTRIES, ClipChain, VideoColors, missing_tags, stated_colors, to_bt709
from reelskit.film.clip_fill import background, blur_size, on_background
from reelskit.film.look import look_filters
from reelskit.film.scene import Clip, Scene
from reelskit.film.soundtrack import SAMPLE_RATE, Track, prepare, save_sound
from reelskit.film.spec import Audio, FilmSpec
from reelskit.film.speed import Speed, speed_of, tempo
from reelskit.film.stabilize import FILTERS, Plan, Shot, steady, strength, transform, without_filters
from reelskit.film.window import Point, focus_points, keys, outside, saved_path, window_filters
from reelskit.sound.in_place import IN_PLACE

COLOR_FILTERS = ("zscale", "tonemap")
PROGRAMS = ("ffmpeg", "ffprobe")
SEEK_MARGIN_S = 1.0
CLIP = "clip"
FRAME_SHIFT = 0.2
MEASURABLE_S = 0.5
RATE_SLACK = 0.01
_ENTRIES = (
    f"stream=codec_type,width,height,{COLOR_ENTRIES},start_time,duration,avg_frame_rate"
    ":stream_disposition=attached_pic:stream_side_data=rotation:format=start_time,duration"
)


@dataclass(frozen=True, slots=True)
class Source(VideoColors):
    """Facts about a video file. ``size`` is the stored one, and a ``turned`` picture is shown upright."""

    file: Path
    size: tuple[int, int]
    duration: float
    has_sound: bool = False
    turned: bool = False
    rate: float = 0

    @property
    def upright_size(self) -> tuple[int, int]:
        return self.size[::-1] if self.turned else self.size


@dataclass(frozen=True, slots=True)
class Part:
    """The part of a video that one scene shows, with the frames of the film that it fills.

    ``plan`` moves the pictures against the shake. A part with ``behind`` is the background of that scene or film.
    """

    clip: Clip
    source: Source
    frames: range
    plan: Plan | None = None
    behind: int | None = None
    points: tuple[Point, ...] = ()

    def moving(self, fps: int) -> int:
        """Return how many frames pass before the picture is held. A scene always shows at least one."""
        return max(len(self.frames) - round(self.clip.hold * fps), min(len(self.frames), 1))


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


def _picture_rate(stream: dict[str, Any]) -> float:
    above, _, below = str(stream.get("avg_frame_rate", "0/0")).partition("/")
    return float(above) / float(below) if float(below or 0) else 0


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
        has_sound=any(item["codec_type"] == "audio" for item in streams),
        **stated_colors(picture),
        turned=is_turned(picture),
        rate=_picture_rate(picture),
    )


def _camera(clip: Clip, root: Path) -> tuple[Point, ...]:
    if clip.reframe is not None:
        return saved_path(root / clip.reframe, clip.file)
    return () if clip.focus is None else focus_points(clip.focus, root)


def read_parts(spec: FilmSpec, root: Path) -> list[Part]:
    """Read the video of every scene with a clip."""
    parts: list[tuple[Clip, range, int | None]] = [
        (scene.clip, scene.frames(spec.fps), None) for scene in spec.scenes if scene.clip is not None
    ]
    for number, look in spec.backgrounds.items():
        if look.clip is not None:
            total = range(round(spec.duration_s * spec.fps))
            frames = total if number == FILM else spec.scenes[number].frames(spec.fps)
            parts.append((Clip(look.clip, look.from_s, lut=spec.lut), frames, number))
    if parts and shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe was not found in PATH, a film with clips needs it")
    return [
        Part(
            clip,
            read_source((root / clip.file).resolve()),
            frames,
            behind=of,
            points=_camera(clip, root),
        )
        for clip, frames, of in parts
    ]


def scaled(parts: Sequence[Part], spec: FilmSpec) -> list[Part]:
    """Return the parts with the clips of the scaled film, whose places fit its size."""
    clips = (scene.clip for scene in spec.scenes if scene.clip is not None)
    return [part if part.behind is not None else replace(part, clip=next(clips)) for part in parts]


def _opened_at(clip: Clip) -> float:
    """Return where reading starts, a moment early or at the beginning.

    After a jump to a key frame some files cannot show the pictures just before it. AVI files need no jump near 0.
    """
    return clip.from_s - SEEK_MARGIN_S if clip.from_s > 2 * SEEK_MARGIN_S else 0


def inputs(parts: Sequence[Part]) -> list[str]:
    """Open each video a moment before its part. The files stay in their places, because a filter cannot open them."""
    arguments: list[str] = []
    for part in parts:
        if start := _opened_at(part.clip):
            arguments += ["-noaccurate_seek", "-ss", f"{start:.6f}"]
        arguments += video_input(part.source.file)
    return arguments


def invented_frames(speed: Speed, rate: float, fps: int) -> float | None:
    """Return the frame rate that the video needs for its slowest part, when it has too few frames of its own."""
    needed = fps / speed.lowest
    return needed if speed.lowest < 1 and 0 < rate < needed * (1 - RATE_SLACK) else None


def _frame_rate(part: Part, fps: int) -> list[str]:
    """Pick the picture of every film frame.

    The shift by a fifth of a frame keeps the choice of pictures even where a file rounds its times, as MKV does.
    A slow motion with too few frames gets frames in between before its times change.
    """
    lead = part.clip.from_s - _opened_at(part.clip)
    speed = speed_of(part.clip.speed)
    if speed.is_normal:
        return [f"setpts=PTS{FRAME_SHIFT / fps - lead:+.6f}/TB", f"fps={fps}:start_time=0"]
    needed = invented_frames(speed, part.source.rate, fps)
    between = [f"minterpolate=fps={needed:.4f}:mi_mode=mci"] if needed else []
    curve = speed.expression(f"(T-{lead:.6f})", part.moving(fps) / fps)
    return [*between, f"setpts='({curve}+{FRAME_SHIFT / fps:.6f})/TB'", f"fps={fps}:start_time=0"]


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
    source, pictures = part.source, _frame_rate(part, fps)
    shot = Shot(source.file, inputs([part]), pictures, source.upright_size, part.moving(fps), fps)
    return replace(part, plan=steady(shot, asked, root, _run))


def steadied(parts: Sequence[Part], root: Path, fps: int) -> list[Part]:
    """Plan a calm path for every clip that asks for it."""
    return [_steadied(part, root, fps) for part in parts]


def _lut_file(number: int) -> str:
    return f"lut{number}.cube"


def save_luts(parts: Sequence[Part], root: Path, folder: Path) -> None:
    """Copy each LUT under a plain name into the folder where ffmpeg runs."""
    for number, part in enumerate(parts):
        if part.clip.lut is not None:
            shutil.copyfile(root / part.clip.lut, folder / _lut_file(number))


def _moves_file(number: int) -> str:
    return f"clip{number}.trf"


def save_moves(parts: Sequence[Part], folder: Path) -> None:
    """Write the planned moves into the folder where ffmpeg runs."""
    for number, part in enumerate(parts):
        if part.plan is not None:
            part.plan.save(folder / _moves_file(number))


def _place(frames: range, moving: int) -> list[str]:
    """Fill every frame of the scene, and hold the last picture after ``moving`` frames or where the video ends."""
    return [
        "format=rgb24",
        *([f"trim=end_frame={moving}"] if moving < len(frames) else []),
        "tpad=stop=-1:stop_mode=clone",
        f"trim=end_frame={len(frames)}",
        f"setpts=PTS+{frames.start}",
    ]


def video_colors(source: Source) -> list[str]:
    """Return the filters that give a video the colors of a film. Usual colors stay as they are and only get tags."""
    return [*missing_tags(source, source.size), *to_bt709(source)]


def _fit(fit: str, size: tuple[int, int]) -> list[str]:
    """Scale to the whole frame and cut off the rest, or show the whole picture inside the frame."""
    width, height = size
    side = "min" if fit == "contain" else "max"
    scaled = f"w={side}({width}\\,round({height}*dar)):h={side}({height}\\,round({width}/dar))"
    scale = f"scale={scaled}:flags=bicubic+accurate_rnd+full_chroma_int"
    return [scale] if fit == "contain" else [scale, f"crop={width}:{height}"]


def _cropped(clip: Clip) -> list[str]:
    if clip.crop is None:
        return []
    x, y, width, height = clip.crop
    return [f"crop={width}:{height}:{x}:{y}"]


def _filled(clip: Clip, size: tuple[int, int], fps: int, number: int) -> list[str]:
    """Scale the clip into the place below its ``y``, and put it on its background when it has a ``fill``."""
    picture = _fit(clip.fit, (size[0], size[1] - (clip.y or 0)))
    if clip.fill is None:
        return picture
    cover = _fit("cover", blur_size(size) if clip.fill == "blur" else size)
    return [on_background(clip, picture, background(clip, cover, size, fps, number), number)]


def _focus(part: Part, size: tuple[int, int], fps: int) -> list[str]:
    if not part.points:
        return []
    clip = part.clip
    place = (size[0], size[1] - (clip.y or 0))
    speed, length = speed_of(clip.speed), part.moving(fps) / fps
    follow = clip.reframe is not None
    path = keys(part.points, part.source.upright_size, place, speed, clip.from_s, length, follow)
    stretched = f"scale={place[0]}:{place[1]}:flags=bicubic+accurate_rnd+full_chroma_int"
    return [*window_filters(path, fps, follow), stretched, "setsar=1"]


def _boomerang(clip: Clip, fps: int, number: int) -> list[str]:
    """Play the first pictures forward and backward. The two turning pictures are shown once."""
    if clip.boomerang is None:
        return []
    frames = round(clip.boomerang * fps)
    back = f"[bb{number}]trim=start_frame=1:end_frame={frames - 1},reverse,setpts=PTS-STARTPTS[br{number}]"
    return [
        f"trim=end_frame={frames}",
        f"split[bf{number}][bb{number}];{back};[bf{number}][br{number}]concat=n=2:v=1",
        f"loop=loop=-1:size={2 * frames - 2}",
        f"settb=1/{fps}",
        "setpts=N",
    ]


def _treatment(part: Part, size: tuple[int, int], fps: int, number: int) -> ClipChain:
    return ClipChain(
        frame_rate=_frame_rate(part, fps),
        colors=video_colors(part.source),
        look=look_filters(part.clip.grade, _lut_file(number) if part.clip.lut else None),
        stabilize=transform(_moves_file(number)) if part.plan is not None else (),
        fit=[*_cropped(part.clip), *_focus(part, size, fps), *_filled(part.clip, size, fps, number)],
        play=_boomerang(part.clip, fps, number),
    )


def chains(parts: Sequence[Part], first_input: int, size: tuple[int, int], fps: int) -> list[str]:
    """Return the filters that turn each video into RGB pictures at the size, frame rate and time of its scene."""
    places = [",".join(_place(part.frames, part.moving(fps))) for part in parts]
    return [
        f"[{first_input + index}:V:0]{_treatment(part, size, fps, index)},{places[index]}[clip{index}]"
        for index, part in enumerate(parts)
    ]


def layers(parts: Sequence[Part]) -> list[str]:
    """Return the filters that paint the videos in the frame. A filled clip is already as large as the frame."""
    tops = ["0" if part.clip.fill else part.clip.top for part in parts]
    return [f"[clip{index}]overlay=x=(W-w)/2:y={top}:eof_action=pass:format=rgb" for index, top in enumerate(tops)]


def _at_speed(speed: Speed, length: float) -> str:
    """Play each part of constant speed at its own tempo, in its place. The parts where the speed changes are silent."""
    pieces = speed.pieces(length)
    chains: list[str] = []
    for piece in pieces:
        early, faster = tempo(piece.first) if piece.is_constant else (0, ["volume=0"])
        filters = [f"atrim=start={piece.start:.6f}:end={piece.start + piece.span:.6f}", "asetpts=PTS-STARTPTS", *faster]
        filters += [f"adelay={early}S:all=1"] if early else []
        filters += [f"apad=whole_dur={piece.length:.6f}", f"atrim=end={piece.length:.6f}"]
        chains.append(",".join(filters))
    if len(chains) == 1:
        return chains[0]
    split = "".join(f"[in{number}]" for number in range(len(chains)))
    parts = [f"[in{number}]{chain}[out{number}]" for number, chain in enumerate(chains)]
    joined = "".join(f"[out{number}]" for number in range(len(chains)))
    return ";".join([f"asplit={len(chains)}{split}", *parts, f"{joined}concat=n={len(chains)}:v=0:a=1"])


def _sound_track(part: Part, fps: int, lufs: float, out: Path) -> Track:
    """Cut the sound of a clip, bring it to the target and move it to the start of its scene.

    Loudness is measured in blocks of 0.4 s, so the sound of a shorter scene is filled up with silence.
    """
    length = part.moving(fps) / fps
    whole = max(length, MEASURABLE_S)
    speed = speed_of(part.clip.speed)
    played = [] if speed.is_normal else [_at_speed(speed, length)]
    used = length if speed.is_normal else speed.source(length)
    filters = ",".join([IN_PLACE, "aformat=channel_layouts=stereo", *played, f"apad=whole_dur={whole:.6f}"])
    cut = ["-ss", f"{part.clip.from_s:.6f}", "-t", f"{used:.6f}", *video_input(part.source.file)]
    save_sound([*cut, "-map", "0:a:0", "-af", filters], out)
    try:
        track = prepare(Audio(out.name, volume=part.clip.volume), out.parent, whole, lufs)
    except ValueError as error:
        raise ValueError(f"the used part of {part.source.file.name} is silent, set its volume to 0") from error
    delay = round(part.frames.start / fps * SAMPLE_RATE)
    return Track(track.file, f"{track.filters},adelay={delay}S:all=1", CLIP)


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


def color_problems(name: str, source: Source) -> list[str]:
    if not source.has_wide_colors or not (missing := _missing_filters(COLOR_FILTERS)):
        return []
    return [
        f"the clip {name} has HDR or wide colors, and this ffmpeg has no {' and '.join(missing)} to convert "
        "them. Install a full build of ffmpeg or save the clip with BT.709 colors"
    ]


def _source_problems(scene: Scene, clip: Clip, source: Source, fps: int) -> list[str]:
    """Compare a scene with its video. One frame may be missing, because a file rarely ends at a full second."""
    problems: list[str] = []
    length, left = scene.end - scene.start, max(source.duration - clip.from_s, 0)
    speed = speed_of(clip.speed)
    played = length - clip.hold
    needed = speed.source(played if clip.boomerang is None else min(played, clip.boomerang))
    if round((needed - left) * fps / speed.points[-1][1], 6) > 1:
        uses = "" if speed.is_normal else f" and needs {needed:.2f} s of it"
        advice = "Shorten the scene, lower from_s, set a longer hold or use a longer clip"
        problems.append(
            f"the clip {clip.file} is shorter than its scene: {left:.2f} s are left after from_s {clip.from_s:g}, "
            f"the scene lasts {length:g} s{uses}. {advice}"
        )
    if clip.volume and not source.has_sound:
        problems.append(f"the clip {clip.file} has no sound, set its volume to 0")
    problems += color_problems(clip.file, source)
    if clip.crop is not None:
        x, y, width, height = clip.crop
        across, down = source.upright_size
        if x + width > across or y + height > down:
            problems.append(f"the crop of {clip.file} reaches outside its {across}x{down} pixels")
    if strength(clip.stabilize) and (missing := _missing_filters(FILTERS)):
        problems.append(without_filters(f"the clip {clip.file}", missing))
    return problems


def _focus_problems(clip: Clip, file: Path | None, root: Path) -> list[str]:
    try:
        points = _camera(clip, root)
        size = read_source(file).upright_size if file else None
    except ValueError as error:
        return [str(error)]
    if size is None or not (wrong := outside(points, size)):
        return []
    place = f"{wrong[0].x:g}, {wrong[0].y:g}"
    return [f"the focus point {place} lies outside the clip {clip.file}, which has {size[0]}x{size[1]} pixels"]


def clip_problems(spec: FilmSpec, root: Path) -> list[str]:
    """Return what stops a clip from filling its scene. Without ffmpeg only the presence of the files is checked."""
    problems: list[str] = []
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
        if scene.clip.lut is not None and not (root / scene.clip.lut).is_file():
            found.append(f"missing LUT file: {scene.clip.lut} (put it in work/assets/luts)")
        found += scene.clip.problems(root, spec.size[1])
        if scene.clip.focus is not None or scene.clip.reframe is not None:
            found += _focus_problems(scene.clip, file if can_read and file.is_file() else None, root)
        problems += [f"scene {index}: {problem}" for problem in found]
    return problems


def _speed_notes(spec: FilmSpec, root: Path) -> list[str]:
    notes: list[str] = []
    for index, scene in enumerate(spec.scenes, start=1):
        if scene.clip is None or speed_of(scene.clip.speed).lowest >= 1 or not (root / scene.clip.file).is_file():
            continue
        try:
            rate = read_source(root / scene.clip.file).rate
        except ValueError:
            continue
        if invented_frames(speed_of(scene.clip.speed), rate, spec.fps):
            notes.append(
                f"scene {index}: the clip {scene.clip.file} has {rate:.4g} fps, so slow motion invents frames. "
                f"Without them the lowest speed is {min(spec.fps / rate, 1):.3g}"
            )
    return notes


def clip_notes(spec: FilmSpec, root: Path | None = None) -> list[str]:
    """Say what ``clip_problems`` could not check, and which slow motion needs more frames than its video has."""
    missing = _missing_programs() if any(scene.clip for scene in spec.scenes) else []
    if not missing:
        return _speed_notes(spec, root) if root else []
    return [f"{' and '.join(missing)} not found in PATH, so the length, sound and colors of the clips were not checked"]
