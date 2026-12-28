"""Cuts parts out of recordings and joins them to one clip in which the sound stays in step with the picture.

Every part gets a whole number of frames and exactly as many samples of sound, so no difference can grow from cut to
cut. The parts reach one encoder as plain pixels and samples: joined files would move the sound at every border.
"""

from __future__ import annotations

import subprocess
import tempfile
from array import array
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import pairwise
from operator import add
from pathlib import Path
from typing import IO

from reelskit import progress
from reelskit.delivery.encoding import COLOR_TAGS, video_arguments, video_filter
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import SIZES, Quality, Size
from reelskit.delivery.recording import Recording, same_shape
from reelskit.delivery.runner import require_ffmpeg
from reelskit.delivery.video_input import video_input
from reelskit.film.clips import FRAME_SHIFT, SEEK_MARGIN_S, video_colors
from reelskit.film.soundtrack import SAMPLE_RATE
from reelskit.standards import CUT_CROSS_FADE_S, CUT_FADE_S, LAYOUT_SIZE
from reelskit.work_folder import work_folder

MARK = "clip of a cut list, saved by reels cut"
SHAPE_TOLERANCE = 0.01
SAMPLE_BYTES = 8
TEMPO_DELAY = 1024
TEMPO_LIMIT = 2
ENDED_S = 1.0
SCALING = "bicubic+accurate_rnd+full_chroma_int+bitexact"
TURNS = {90: ("transpose=clock",), 180: ("hflip", "vflip"), 270: ("transpose=cclock",)}
MIRRORS = {"horizontal": ("hflip",), "vertical": ("vflip",)}


@dataclass(frozen=True, slots=True)
class Piece:
    """One part of a recording with the frames of the clip that it fills."""

    recording: Recording
    start: float
    speed: float
    frames: range
    zoom: float = 1.0
    volume: float = 0.0
    rotate: int = 0
    flip: str = ""

    @property
    def size(self) -> tuple[int, int]:
        width, height = self.recording.size
        return (height, width) if self.rotate in (90, 270) else (width, height)


@dataclass(frozen=True, slots=True)
class Edge:
    """The sound at one end of a part: the samples that fade and how many of them lie outside the part."""

    fade: int
    outside: int = 0
    curve: str = "tri"


@dataclass(frozen=True, slots=True)
class CutClip:
    pieces: tuple[Piece, ...]
    size: tuple[int, int]
    rate: Fraction
    cross_fade: float = CUT_CROSS_FADE_S

    @property
    def frames(self) -> int:
        return self.pieces[-1].frames.stop

    @property
    def seconds(self) -> float:
        return float(self.frames / self.rate)

    @property
    def has_sound(self) -> bool:
        return any(piece.recording.channels for piece in self.pieces)

    def second(self, frame: int) -> float:
        """Return the moment of the clip at which a frame starts."""
        return float(frame / self.rate)

    def sample(self, frame: int) -> int:
        """Return the first sample of the sound of a frame."""
        return round(frame * SAMPLE_RATE / self.rate)


def _even(length: float) -> int:
    return max(2, round(length / 2) * 2)


def _clip_size(sizes: Sequence[tuple[int, int]], layout: tuple[int, int]) -> tuple[int, int]:
    """Keep the size of the largest recording. Different shapes share the layout of the film, and each one fills it."""
    width, height = max(sizes) if same_shape(sizes, SHAPE_TOLERANCE) else layout
    return _even(width), _even(height)


def _zooms(parts: Sequence[tuple[Recording, float, float, float]], zoom: float) -> list[float]:
    """Enlarge every second part where one recording jumps, so that the jump looks like a change of the shot."""
    chosen = [1.0]
    for (before, _, end, _), (after, start, _, _) in pairwise(parts):
        if before.file != after.file:
            chosen.append(1.0)
        elif start == end:
            chosen.append(chosen[-1])
        else:
            chosen.append(zoom if chosen[-1] == 1 else 1.0)
    return chosen


def plan(
    parts: Sequence[tuple[Recording, float, float, float]],
    zoom: float = 1.0,
    layout: tuple[int, int] = LAYOUT_SIZE,
    volumes: Sequence[float] = (),
    cross_fade: float = CUT_CROSS_FADE_S,
    turns: Sequence[tuple[int, str]] = (),
) -> CutClip:
    """Give every part its frames. Each one holds a recording, its first and its last second, and the speed."""
    recordings = [recording for recording, *_ in parts]
    rate = max(recording.rate for recording in recordings)
    pieces: list[Piece] = []
    first = 0
    for (recording, start, end, speed), enlarged in zip(parts, _zooms(parts, zoom), strict=True):
        frames = range(first, first + max(1, round((end - start) / speed * rate)))
        pieces.append(Piece(recording, start, speed, frames, enlarged))
        first = frames.stop
    if volumes:
        pieces = [replace(piece, volume=volume) for piece, volume in zip(pieces, volumes, strict=True)]
    if turns:
        pieces = [replace(piece, rotate=rotate, flip=flip) for piece, (rotate, flip) in zip(pieces, turns, strict=True)]
    return CutClip(tuple(pieces), _clip_size([piece.size for piece in pieces], layout), rate, cross_fade)


def has_one_shape(clip: CutClip) -> bool:
    return same_shape([piece.size for piece in clip.pieces], SHAPE_TOLERANCE)


def _opened_at(second: float) -> float:
    """Start to read a moment early, because a jump lands on a key frame. AVI files need no jump near 0."""
    return second - SEEK_MARGIN_S if second > 2 * SEEK_MARGIN_S else 0


def _picture_filters(piece: Piece, clip: CutClip) -> str:
    """Pick the frame of every moment, then bring it to the colors and the size of the clip.

    The shift by a fifth of a frame keeps the choice of frames where a file or the cut list rounds a time.
    """
    offset = piece.start - _opened_at(piece.start)
    width, height = clip.size
    wide, high = _even(width * piece.zoom), _even(height * piece.zoom)
    filters = [
        "settb=AVTB",
        f"setpts=(PTS-{offset:.6f}/TB)/{piece.speed:g}+{float(FRAME_SHIFT / clip.rate):.6f}/TB",
        f"fps={clip.rate}:start_time=0",
        "tpad=stop=-1:stop_mode=clone",
        f"trim=end_frame={len(piece.frames)}",
        *video_colors(piece.recording.source),
        *TURNS.get(piece.rotate, ()),
        *MIRRORS.get(piece.flip, ()),
        f"scale=w=max({wide}\\,round({high}*dar)):h=max({high}\\,round({wide}/dar)):flags={SCALING}",
        f"crop={width}:{height}",
        video_filter(width, height, SCALING),
    ]
    return ",".join(filters)


def _tempo(speed: float) -> tuple[int, list[str]]:
    """Return the filters for another speed without another pitch, and how many samples they play too early."""
    if speed == 1:
        return 0, []
    steps = 1 if 1 / TEMPO_LIMIT <= speed <= TEMPO_LIMIT else 2
    factor = speed ** (1 / steps)
    return round(sum(TEMPO_DELAY * factor**step for step in range(steps))), [f"atempo={factor:.9f}"] * steps


def _plain_edge(samples: int) -> Edge:
    return Edge(min(round(CUT_FADE_S * SAMPLE_RATE), samples // 2))


def _continues(before: Piece, after: Piece, samples: int) -> bool:
    end = before.start + samples / SAMPLE_RATE * before.speed
    same = before.recording.file == after.recording.file and before.speed == after.speed
    return same and abs(end - after.start) * SAMPLE_RATE < 1


def _edges(clip: CutClip) -> list[tuple[Edge, Edge]]:
    """Return both ends of every part. At a join with a cross-fade half of it lies outside each of the two parts.

    Sound that goes on across a join fades in a straight line, two different sounds keep their power.
    """
    lengths = [clip.sample(piece.frames.stop) - clip.sample(piece.frames.start) for piece in clip.pieces]
    heads = [_plain_edge(length) for length in lengths]
    tails = list(heads)
    for index, (before, after) in enumerate(pairwise(clip.pieces)):
        fade = min(round(clip.cross_fade * SAMPLE_RATE), lengths[index], lengths[index + 1])
        if fade:
            curve = "tri" if _continues(before, after, lengths[index]) else "qsin"
            tails[index] = Edge(fade, fade - fade // 2, curve)
            heads[index + 1] = Edge(fade, fade // 2, curve)
    return list(zip(heads, tails, strict=True))


def _fade(kind: str, edge: Edge, start: int | None = None) -> str:
    at = "" if start is None else f":ss={start}"
    curve = "" if edge.curve == "tri" else f":curve={edge.curve}"
    return f"afade=t={kind}{at}:ns={edge.fade}{curve}"


def _sound_filters(piece: Piece, samples: int, head: Edge | None = None, tail: Edge | None = None) -> str:
    """Cut exact samples and fade both ends, so that no border can click. A mono sound keeps its level.

    Where the recording starts too late for the sound before the part, silence takes its place.
    """
    head, tail = head or _plain_edge(samples), tail or _plain_edge(samples)
    total = head.outside + samples + tail.outside
    early, tempo = _tempo(piece.speed)
    first = round((piece.start - _opened_at(piece.start)) * SAMPLE_RATE)
    before = round(head.outside * piece.speed)
    missing = max(0, before - first)
    delay = early + missing
    return ",".join(
        [
            f"aresample={SAMPLE_RATE}:async=1:first_pts=0",
            "pan=stereo|c0=c0|c1=c0" if piece.recording.channels == 1 else "aformat=channel_layouts=stereo",
            *([f"adelay={delay}S:all=1"] if delay else []),
            f"atrim=start_sample={first - before + missing}",
            "asetpts=N/SR/TB",
            *tempo,
            f"apad=whole_len={total}",
            f"atrim=end_sample={total}",
            *([f"volume={piece.volume:g}dB"] if piece.volume else []),
            _fade("in", head),
            _fade("out", tail, total - tail.fade),
        ]
    )


def _decoder(piece: Piece, *output: str) -> list[str]:
    opened = _opened_at(piece.start)
    seek = ["-ss", f"{opened:.6f}"] if opened else []
    return ["ffmpeg", "-v", "error", "-nostdin", *seek, *video_input(piece.recording.file), *output, "-"]


def _decode(piece: Piece, target: IO[bytes], *output: str) -> None:
    result = subprocess.run(_decoder(piece, *output), stdout=target, stderr=subprocess.PIPE, check=False)
    if result.returncode != 0:
        reason = result.stderr.decode("utf-8", "replace").strip()[-400:]
        raise RuntimeError(f"the cut of {piece.recording.file.name} at {piece.start:g} s failed: {reason}")


def _add_sound(sound: IO[bytes], at: int, earlier: bytes) -> None:
    sound.seek(at)
    mixed = array(
        "f", (add(old, new) for old, new in zip(array("f", earlier), array("f", sound.read(len(earlier))), strict=True))
    )
    sound.seek(at)
    sound.write(mixed.tobytes())


def _save_sound(clip: CutClip, out: Path) -> None:
    """Write the sound of all parts one after another. Where a recording has none, the file gets silence.

    The fade out of a part is read back before the next part is written over it, and then added to its fade in.
    """
    progress.start("sound")
    with out.open("w+b", buffering=0) as sound:
        for piece, (head, tail) in zip(clip.pieces, _edges(clip), strict=True):
            first, last = clip.sample(piece.frames.start), clip.sample(piece.frames.stop)
            end = last
            if piece.recording.channels:
                at = (first - head.outside) * SAMPLE_BYTES
                sound.seek(at)
                earlier = sound.read(head.fade * SAMPLE_BYTES) if head.outside else b""
                sound.seek(at)
                filters = _sound_filters(piece, last - first, head, tail)
                _decode(piece, sound, "-map", "0:a:0", "-af", filters, "-f", "f32le")
                if earlier:
                    _add_sound(sound, at, earlier)
                end += tail.outside
            sound.truncate(end * SAMPLE_BYTES)


def _output_size(width: int) -> Size:
    return next((size for size in SIZES.values() if size.width >= width), SIZES["4k"])


def _encoder(clip: CutClip, sound: Path | None, quality: Quality, out: Path, made_from: str) -> list[str]:
    width, height = clip.size
    rate = float(clip.rate)
    pixels = ["-f", "rawvideo", "-pix_fmt", "yuv420p", "-video_size", f"{width}x{height}", "-framerate", f"{clip.rate}"]
    command = ["ffmpeg", "-v", "error", "-y", *pixels, "-i", "-"]
    if sound:
        command += ["-f", "f32le", "-ar", str(SAMPLE_RATE), "-ch_layout", "stereo", "-i", str(sound)]
        command += ["-c:a", "aac", "-b:a", "320k"]
    command += ["-vf", f"{COLOR_TAGS},{progress.FRAME_FILTER}"]
    command += [*video_arguments(rate, _output_size(min(width, height)), quality), "-metadata", f"comment={MARK}"]
    return [*command, "-metadata", f"description={made_from}", "-movflags", "+faststart", str(out)]


@contextmanager
def _encoding(command: list[str], frames: int) -> Iterator[IO[bytes]]:
    """Run the encoder and give its input. An encoder that stops too early explains every other error."""
    progress.start("frames", frames)
    with tempfile.TemporaryFile() as errors, progress.read_frames() as output:
        encoder = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output, stderr=errors)
        assert encoder.stdin is not None
        try:
            yield encoder.stdin
        except RuntimeError:
            with suppress(subprocess.TimeoutExpired):
                encoder.wait(ENDED_S)
            if encoder.returncode in (None, 0):
                raise
        else:
            encoder.stdin.close()
            encoder.wait()
        finally:
            if encoder.poll() is None:
                encoder.kill()
            encoder.wait()
            encoder.stdin.close()
        if encoder.returncode != 0:
            errors.seek(0)
            raise RuntimeError(f"ffmpeg failed: {errors.read().decode('utf-8', 'replace').strip()[-600:]}")


def save(clip: CutClip, quality: Quality, out: Path, made_from: str) -> None:
    """Write the clip. The recordings are only read, and an old clip stays until the new one is ready.

    ``made_from`` is the mark of the cut list, which the clip keeps in its metadata.
    """
    require_ffmpeg()
    with replacing(out) as unfinished, work_folder() as folder:
        sound = folder / "sound.raw" if clip.has_sound else None
        if sound:
            _save_sound(clip, sound)
        with _encoding(_encoder(clip, sound, quality, unfinished, made_from), clip.frames) as pixels:
            for piece in clip.pieces:
                filters = _picture_filters(piece, clip)
                output = ("-map", "0:V:0", "-an", "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo")
                _decode(piece, pixels, *output, "-abort_on", "empty_output")
