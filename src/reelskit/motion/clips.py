from __future__ import annotations

import json
import math
import shutil
import subprocess
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from reelskit.delivery.output import require_unused
from reelskit.delivery.video_input import is_turned, video_input
from reelskit.film.clip_chain import COLOR_ENTRIES, ClipChain, VideoColors, missing_tags, stated_colors, to_bt709
from reelskit.film.clip_look import Look, look_at
from reelskit.film.clip_speed import Pace, Ramp, read_pace, read_ramp, speed_steps
from reelskit.film.cube import read_cube
from reelskit.film.light_copy import Used, light_copies, seek
from reelskit.film.stabilize import (
    FILTERS,
    Plan,
    Runner,
    Shot,
    SteadyReport,
    steady,
    strength,
    transform,
    without_filters,
)
from reelskit.motion.access import CACHE, Access, Refused, film_access, project_folder
from reelskit.motion.camera import Camera, MotionError
from reelskit.motion.spec import MotionSpec

HD_LINES = 720
EXACT = "flags=bicubic+accurate_rnd+bitexact"
JPEG_SCALE = 2
BYTES_PER_PIXEL = 1.0
EARLY_FRAMES = 0.1
RUN_GAP_S = 1.0
WAIT_S = 0.1
MOVES_FILE = "moves.trf"
LUT_FILE = "look.cube"

type SlowReport = Callable[[Sequence[str]], None]
type Job = tuple[int, Cut, Recording]


@dataclass(frozen=True, slots=True)
class Recording(VideoColors):
    """Picture of a video file as a player shows it. ``start`` is the time stamp of its first moment.

    ``pixels`` is the size that the filters of ffmpeg get. It differs for oblong pixels. ``pace`` is there for a clip
    with its own speed.
    """

    width: int
    height: int
    start: float = 0.0
    end: float = math.inf
    pixels: tuple[int, int] = (0, 0)
    pace: Pace | None = None

    def cover(self, width: float, height: float) -> tuple[int, int]:
        """Return the smallest size that still covers the box. A small picture is not enlarged."""
        factor = min(1.0, max(width / self.width, height / self.height))
        return max(1, round(self.width * factor)), max(1, round(self.height * factor))


@dataclass(frozen=True, slots=True)
class Cut:
    """Pictures of one clip that the film shows. Number ``n`` is the second ``n / fps`` of the clip in the film.

    ``stabilize`` is the strength against the shake, or 0. ``look`` changes the colors.
    """

    name: str
    file: Path
    start: float
    ramp: Ramp
    fps: int
    pictures: tuple[int, ...]
    stabilize: float = 0.0
    look: Look = field(default_factory=Look)

    def second(self, picture: int) -> float:
        return self.start + self.ramp.position(picture / self.fps)

    def runs(self) -> list[range]:
        """Group the pictures. A short gap is cut too, because a new start of ffmpeg takes longer."""
        limit = max(1.0, RUN_GAP_S * self.fps)
        breaks = [index for index, (a, b) in enumerate(pairwise(self.pictures), 1) if b - a > limit]
        edges = pairwise([0, *breaks, len(self.pictures)])
        return [range(self.pictures[first], self.pictures[last - 1] + 1) for first, last in edges]


def shown_moments(spec: MotionSpec, frames: range) -> list[float]:
    """Return the first and the last sample of each frame.

    ``Camera.expose`` takes these two first, and a clip keeps its picture for the rest of the frame.
    """
    return [time for frame in frames for time in dict.fromkeys(spec.sample_times(frame)[:: max(1, spec.samples - 1)])]


def cache_folder(page: str, root: Path) -> Path:
    """Return a folder that the film page may read, as a path from the served folder.

    It is in the project of the page, or next to a page that belongs to no project.
    """
    return (project_folder(root, page) or Path(page).parent) / CACHE / "clips"


def _find(clip: dict[str, Any], address: str, kind: str, access: Access) -> Path:
    """Find a file of a clip. It follows the same rules as the files that the browser loads for the page."""
    path = unquote(address).lstrip("/")
    try:
        return access.find(address)
    except Refused as reason:
        raise MotionError(f"cannot load {path} of {clip['name']}: {reason}") from None
    except FileNotFoundError:
        advice = f"Put the {kind} there or correct the path, which starts at the folder of the film page"
        raise MotionError(f"{clip['name']}: there is no file {path}. {advice}") from None


def _own_lut(clip: dict[str, Any], address: str, access: Access) -> Path:
    file = _find(clip, address, "LUT", access)
    try:
        read_cube(file)
    except ValueError as error:
        raise MotionError(f"{clip['name']}: {error}") from None
    return file


def read_cut(clip: dict[str, Any], access: Access, spec: MotionSpec) -> Cut:
    """Find the files of a clip and read its settings."""
    file, own = _find(clip, clip["path"], "video", access), clip["lut"]
    look = look_at(file, access.root, spec.corrections, spec.lut if own is None else None)
    if own:
        look = replace(look, lut=_own_lut(clip, own, access))
    pictures, steady = tuple(sorted(clip["pictures"])), strength(clip["stabilize"])
    return Cut(clip["name"], file, clip["from"], read_ramp(clip["speed"]), spec.fps, pictures, steady, look)


def _facts(answer: dict[str, Any]) -> Recording:
    """Turn the answer of ffprobe into the shown picture, with the rotation of a phone and without oblong pixels."""
    stream, file = answer["streams"][0], answer["format"]
    across, down = map(int, stream.get("sample_aspect_ratio", "1:1").split(":"))
    width, height = round(stream["width"] * (across / down if across and down else 1)), stream["height"]
    pixels = stream["width"], stream["height"]
    if is_turned(stream):
        width, height, pixels = height, width, pixels[::-1]
    start = float(file.get("start_time", 0))
    end = math.inf
    if "duration" in stream:
        end = float(stream.get("start_time", start)) + float(stream["duration"]) - start
    elif "duration" in file:
        end = float(file["duration"])
    return Recording(width, height, start, end, pixels, None, **stated_colors(stream))


def read_recording(cut: Cut) -> Recording:
    """Ask ffprobe about the video file or say what is wrong with it."""
    if shutil.which("ffprobe") is None:
        raise MotionError(f"ffprobe was not found in PATH, and {cut.name} needs it. It is a part of ffmpeg")
    stream = f"width,height,start_time,duration,sample_aspect_ratio,{COLOR_ENTRIES}"
    entries = f"stream={stream}:stream_side_data=rotation:format=start_time,duration"
    command = ["ffprobe", "-v", "error", "-select_streams", "V:0", "-show_entries", entries, "-of", "json"]
    result = subprocess.run(
        [*command, *video_input(cut.file)], capture_output=True, encoding="utf-8", errors="replace", check=False
    )
    if result.returncode != 0:
        raise MotionError(f"{cut.name} is damaged, not fully copied or not a video")
    try:
        recording = _facts(json.loads(result.stdout))
    except IndexError:
        raise MotionError(f"{cut.name} has no video stream") from None
    return replace(recording, pace=read_pace(cut.ramp, cut.file, cut.fps))


def require_length(cut: Cut, recording: Recording) -> None:
    """Refuse a clip that ends before the film stops showing it."""
    available = cut.ramp.moment(recording.end - cut.start) * cut.fps - EARLY_FRAMES
    if cut.pictures[-1] < available:
        return
    ends = f"but the video ends at {recording.end:.2f} s"
    if available <= 0:
        raise MotionError(f"{cut.name} starts too late: from is {cut.start:g} s, {ends}")
    longest = math.floor(math.ceil(available) / cut.fps * 1000) / 1000
    needed = f"the film needs it up to {cut.second(cut.pictures[-1] + 1):.2f} s, {ends}"
    raise MotionError(
        f"{cut.name} is too short: {needed}. Set duration to {longest:g} or less, or a smaller from or speed"
    )


def require_space(needed: float, folder: Path) -> None:
    free = shutil.disk_usage(folder).free
    if free < needed:
        sizes = f"can take {needed / 1e9:.1f} GB, but only {free / 1e9:.1f} GB are free"
        raise MotionError(f"the pictures of the video clips {sizes}. Free some space or render a shorter part")


def _first_read(recording: Recording, run: range) -> int:
    """Return the number of the first picture that a run takes from the file, counted at the rate of ``_rate``."""
    return recording.pace.first_picture(run.start) if recording.pace else run.start


def _rate(cut: Cut, recording: Recording) -> Fraction:
    """Return how many pictures per second are read. A clip with its own speed needs all pictures of the file."""
    return recording.pace.rate if recording.pace else Fraction(cut.fps)


def _opening(cut: Cut, recording: Recording, first: int) -> list[str]:
    second = recording.start + cut.start + first / _rate(cut, recording)
    return ["-copyts", *seek(second), *video_input(cut.file)]


def _frame_rate(cut: Cut, recording: Recording, first: int) -> list[str]:
    """Pick the pictures from the first one on.

    A picture is the last frame of the video that has begun at its moment. A frame that begins less than a tenth of a
    film frame later counts too, because the time stamps of phones and containers are rounded. The numbers are counted
    from the time stamps of the file and not from the place where the reading starts, so every run gives the same ones.
    The start of a run is rounded down, because ffmpeg drops the last frame of the video for a run that starts later.
    """
    rate = _rate(cut, recording)
    begin = round((recording.start + cut.start) * 1_000_000)
    early = round(EARLY_FRAMES / rate * 1_000_000)
    start = first * 1_000_000 // rate / 1_000_000
    return [f"settb=AVTB,setpts=PTS-{begin}-{early}", f"fps={rate}:round=up:start_time={start:.6f}"]


def cut_arguments(cut: Cut, recording: Recording, size: tuple[int, int], run: range, target: Path) -> list[str]:
    """Return the ffmpeg arguments that save one run of pictures.

    Without the exact flags the scaler rounds differently from run to run.
    """
    is_bt709 = recording.matrix is None and not recording.has_wide_colors and min(size) >= HD_LINES
    guess = "bt709" if is_bt709 else ""
    matrix = f":in_color_matrix={guess}" if guess else ""
    colors = [*missing_tags(recording, (recording.width, recording.height)), *to_bt709(recording)]
    scale, first = f"scale={size[0]}:{size[1]}{matrix}:{EXACT}", _first_read(recording, run)
    every = _frame_rate(cut, recording, first)
    pictures, speed = speed_steps(recording.pace, every, scale, run.start, is_stabilized=bool(cut.stabilize))
    treatment = ClipChain(
        frame_rate=pictures,
        colors=colors if recording.has_wide_colors else (),
        stabilize=transform(MOVES_FILE) if cut.stabilize else (),
        speed=speed,
        look=cut.look.steps(LUT_FILE, guess),
        fit=[scale, "setsar=1"],
    )
    jpeg = f"scale=out_color_matrix=bt601:out_range=pc:{EXACT},format=yuvj444p"
    pattern = f"{str(target).replace('%', '%%')}/%06d.jpg"
    return [
        *_opening(cut, recording, first),
        *("-map", "0:V:0", "-vf", f"{treatment},{jpeg}", "-fps_mode", "passthrough"),
        *("-frames:v", str(len(run)), "-q:v", str(JPEG_SCALE), "-start_number", str(run.start), pattern),
    ]


def _color_problem(name: str, reason: str) -> str:
    """Explain a failure of the filter ``zscale``, which is missing or does not know the colors."""
    if "No such filter" not in reason:
        return f"{name} has colors that ffmpeg cannot convert. Save the clip with BT.709 colors"
    return (
        f"{name} has HDR or wide colors, and this ffmpeg has no zscale to convert them. "
        "Install a full build of ffmpeg or save the clip with BT.709 colors"
    )


def _used(cut: Cut, recording: Recording) -> Used:
    first, last = cut.second(cut.pictures[0]), cut.second(cut.pictures[-1] + 1)
    return Used(cut.file, min(recording.pixels), recording.start, first, last)


def _too_slow(jobs: Sequence[Job]) -> list[str]:
    paces = [(cut.name, recording.pace) for _, cut, recording in jobs]
    return [f"{name}: {pace.shortage()}" for name, pace in paces if pace is not None and pace.lacks_pictures]


def _planned(cut: Cut, recording: Recording, last: int, root: Path, run: Runner) -> Plan:
    """Plan the calm path from the beginning of the clip to the last picture that the whole film shows."""
    opening, pictures = _opening(cut, recording, 0), _frame_rate(cut, recording, 0)
    count = recording.pace.pictures(last + 1) if recording.pace else last + 1
    shot = Shot(cut.file, opening, pictures, recording.pixels, count, count / (last + 1) * cut.fps)
    try:
        return steady(shot, cut.stabilize, root, run)
    except MotionError as error:
        if "No such filter" in str(error):
            raise MotionError(without_filters(cut.name, FILTERS)) from None
        raise MotionError(f"cannot stabilize {cut.name}: {error}") from error


@dataclass
class ClipPictures:
    """Pictures of all clips in one render.

    ``run`` starts ffmpeg in a folder, ``check`` raises when the user stops the render, and ``out`` is the film that
    will be saved. ``on_steady`` gets the plan of every stabilized clip, and ``on_slow`` a warning for every clip that
    has too few pictures for its speed. A preview reads heavy clips from their light copies.
    """

    spec: MotionSpec
    root: Path
    scale: float
    times: Sequence[float]
    run: Runner
    open_folder: Callable[[Path], str]
    check: Callable[[], None]
    out: Path | None = None
    on_steady: SteadyReport | None = None
    on_slow: SlowReport | None = None
    for_preview: bool = False
    _turn: threading.Lock = field(default_factory=threading.Lock)
    _address: Future[str] = field(default_factory=Future)

    def prepare(self, camera: Camera) -> str:
        """Return the address of the pictures. The first browser has them cut, and the others wait for it."""
        if self._turn.acquire(blocking=False):
            try:
                self._address.set_result(self._cut_all(camera))
            except BaseException as error:
                self._address.set_exception(error)
                raise
        while True:
            try:
                return self._address.result(WAIT_S)
            except TimeoutError:
                self.check()

    def _cut_all(self, camera: Camera) -> str:
        access = film_access(self.root, self.spec.page, self.spec.allow_folders)
        cuts = [read_cut(clip, access, self.spec) for clip in camera.list_clips(self.times)]
        if self.out is not None:
            require_unused(self.out, [file for cut in cuts for file in (cut.file, cut.look.lut) if file])
        jobs = [(number, cut, read_recording(cut)) for number, cut in enumerate(cuts) if cut.pictures]
        for _, cut, recording in jobs:
            require_length(cut, recording)
        if self.on_slow is not None:
            self.on_slow(_too_slow(jobs))
        box = self.spec.width * self.scale, self.spec.height * self.scale
        pixels = sum(len(cut.pictures) * math.prod(recording.cover(*box)) for _, cut, recording in jobs)
        require_space(pixels * BYTES_PER_PIXEL, self.root)
        if not jobs:
            return ""
        plans = self._plans(camera, jobs)
        cache = cache_folder(self.spec.page, self.root)
        folder = Path(self.open_folder(self.root / cache))
        if self.for_preview:
            jobs, plans = self._lightened(jobs, plans)
        for number, cut, recording in jobs:
            self._cut(cut, recording, recording.cover(*box), folder / str(number), plans.get(number))
        return f"/{quote((cache / folder.name).as_posix())}"

    def _plans(self, camera: Camera, jobs: Sequence[Job]) -> dict[int, Plan]:
        """Plan the calm paths over the whole film, so that a preview and a still show the same picture as the film."""
        shaky = [(number, cut, recording) for number, cut, recording in jobs if cut.stabilize]
        if not shaky:
            return {}
        known = set(self.times)
        others = [time for time in shown_moments(self.spec, range(self.spec.frames)) if time not in known]
        clips = camera.list_clips(others)
        plans = {
            number: _planned(cut, recording, max(clips[number]["pictures"]), self.root, self.run)
            for number, cut, recording in shaky
        }
        if self.on_steady is not None:
            self.on_steady([(cut.name, plans[number]) for number, cut, _ in shaky])
        return plans

    def _lightened(self, jobs: Sequence[Job], plans: dict[int, Plan]) -> tuple[list[Job], dict[int, Plan]]:
        """Read the pictures of heavy clips from their light copies, with calm paths that fit to the smaller ones."""
        used = {number: _used(cut, recording) for number, cut, recording in jobs}
        copies = light_copies(used.values(), self.root, self.run)
        files = {number: copies[part] for number, part in used.items() if part in copies}
        light = [(number, replace(cut, file=files.get(number, cut.file)), recording) for number, cut, recording in jobs]
        fitting = {n: plan.scaled(used[n].shrinking) if n in files else plan for n, plan in plans.items()}
        return light, fitting

    def _cut(
        self, cut: Cut, recording: Recording, size: tuple[int, int], target: Path, plan: Plan | None = None
    ) -> None:
        target.mkdir()
        cut.look.save(target / LUT_FILE)
        try:
            for run in cut.runs():
                if plan is not None:
                    plan.save(target / MOVES_FILE, _first_read(recording, run))
                self.run(cut_arguments(cut, recording, size, run, target), target)
        except MotionError as error:
            if recording.has_wide_colors and "zscale" in str(error):
                raise MotionError(_color_problem(cut.name, str(error))) from None
            raise MotionError(f"cannot cut {cut.name} into pictures: {error}") from error
        for picture in cut.pictures:
            if not (target / f"{picture:06d}.jpg").is_file():
                reason = "The picture ends there or the file is damaged"
                raise MotionError(f"{cut.name} has no picture at {cut.second(picture):.2f} s. {reason}")
