"""Reads a standard MIDI file as notes, beats and bars, and plays it with the instruments of the kit.

Reading needs only the standard library. ``play`` needs the ``motion`` extra, like the instruments.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from reelskit.sound.synth import Audio

    type Instrument = Callable[[float, float], Audio]

DRUM_CHANNEL = 9
_USUAL_TEMPO = 500_000
_DRUMS = {35: "kick", 36: "kick", 38: "snare", 40: "snare", 46: "open_hat"}
_DRUMS |= dict.fromkeys((41, 43, 45, 47, 48, 50), "tom")
_MAX_BYTES = 5_000_000
_MAX_SECONDS = 3600.0
_MAX_BEATS = 100_000


@dataclass(frozen=True, slots=True)
class Note:
    """One note. ``time`` and ``length`` are seconds, ``channel`` counts from 0 and ``strength`` is from 0 to 1."""

    time: float
    length: float
    pitch: int
    strength: float
    channel: int


@dataclass(frozen=True, slots=True)
class Song:
    """Notes in the order of their start, with the second of every beat and of the first beat of every bar."""

    notes: tuple[Note, ...]
    beats: tuple[float, ...]
    bars: tuple[float, ...]
    duration: float

    @property
    def channels(self) -> tuple[int, ...]:
        return tuple(sorted({note.channel for note in self.notes}))


class _Reader:
    def __init__(self, data: bytes, position: int, end: int, name: str) -> None:
        self.data, self.position, self.end, self.name = data, position, end, name

    def error(self, problem: str) -> ValueError:
        return ValueError(f"{self.name}: {problem} at byte {self.position}")

    def take(self, count: int) -> bytes:
        if self.position + count > self.end:
            raise self.error("the file ends too early")
        found = self.data[self.position : self.position + count]
        self.position += count
        return found

    def byte(self) -> int:
        return self.take(1)[0]

    def number(self) -> int:
        """Read a number of variable length."""
        value = 0
        for _ in range(4):
            byte = self.byte()
            value = value << 7 | byte & 0x7F
            if byte < 0x80:
                return value
        raise self.error("a number is longer than four bytes")

    def data_byte(self) -> int:
        byte = self.byte()
        if byte > 0x7F:
            self.position -= 1
            raise self.error("a value of a note is out of range")
        return byte


@dataclass(slots=True)
class _Track:
    notes: list[tuple[int, int, int, int, int]]
    tempos: list[tuple[int, int]]
    meters: list[tuple[int, float]]
    end: int = 0


def _track(reader: _Reader) -> _Track:
    """Read one track with its times in ticks."""
    track = _Track([], [], [])
    open_notes: dict[tuple[int, int], list[tuple[int, int]]] = {}
    tick, status = 0, 0
    while reader.position < reader.end:
        tick += reader.number()
        first = reader.byte()
        if first == 0xFF:
            kind, content = reader.byte(), reader.take(reader.number())
            if kind == 0x2F:
                break
            if kind == 0x51 and len(content) == 3 and any(content):
                track.tempos.append((tick, int.from_bytes(content, "big")))
            if kind == 0x58 and len(content) == 4 and content[0] and content[1] <= 6:
                track.meters.append((tick, content[0] * 4 / 2 ** content[1]))
            status = 0
            continue
        if first in (0xF0, 0xF7):
            reader.take(reader.number())
            status = 0
            continue
        if first >= 0x80:
            if first >= 0xF0:
                raise reader.error(f"unknown event {first:#x}")
            status = first
        elif status:
            reader.position -= 1
        else:
            raise reader.error("a value comes without an event")
        kind, channel = status >> 4, status & 0x0F
        one = reader.data_byte()
        two = 0 if kind in (0xC, 0xD) else reader.data_byte()
        if kind == 0x9 and two:
            open_notes.setdefault((channel, one), []).append((tick, two))
        elif kind in (0x8, 0x9) and (started := open_notes.get((channel, one))):
            start, velocity = started.pop(0)
            track.notes.append((start, tick, one, velocity, channel))
    for (channel, pitch), started in open_notes.items():
        track.notes += [(start, tick, pitch, velocity, channel) for start, velocity in started]
    track.end = tick
    return track


def _clock(division: int, tempos: list[tuple[int, int]]) -> Callable[[float], float]:
    """Return the function that turns ticks into seconds, through every change of the tempo."""
    if division & 0x8000:
        per_second = (256 - (division >> 8)) * (division & 0xFF)
        return lambda tick: tick / per_second
    marks, seconds, tempo = [0], [0.0], [_USUAL_TEMPO]
    for tick, value in sorted(tempos):
        seconds.append(seconds[-1] + (tick - marks[-1]) * tempo[-1] / division / 1e6)
        marks.append(tick)
        tempo.append(value)

    def at(tick: float) -> float:
        index = bisect_right(marks, tick) - 1
        return seconds[index] + (tick - marks[index]) * tempo[index] / division / 1e6

    return at


def _grid(division: int, meters: list[tuple[int, float]], end: int) -> tuple[list[float], list[float]]:
    """Return the ticks of the beats, which are quarter notes, and of the bars up to the end."""
    if division & 0x8000:
        return [], []
    changes = dict(sorted([(0, 4.0), *meters]))
    bars: list[float] = []
    tick, length = 0.0, changes[0]
    while tick < end:
        length = next((value for start, value in reversed(changes.items()) if start <= tick), length)
        bars.append(tick)
        tick += length * division
    return [float(beat) for beat in range(0, end, division)], bars


def read(path: Path) -> Song:
    """Read a MIDI file of format 0 or 1. A damaged file raises ``ValueError`` with the position of the problem."""
    if path.stat().st_size > _MAX_BYTES:
        raise ValueError(f"{path.name}: a MIDI file of more than {_MAX_BYTES // 1_000_000} MB is not read")
    data = path.read_bytes()
    header = _Reader(data, 0, len(data), path.name)
    if header.take(4) != b"MThd" or int.from_bytes(header.take(4), "big") != 6:
        header.position = 0
        raise header.error("this is not a MIDI file")
    layout, count, division = (int.from_bytes(header.take(2), "big") for _ in range(3))
    if layout > 1:
        raise header.error(f"format {layout} is not supported, export the file as format 0 or 1")
    if not division or (division & 0x8000 and not division & 0xFF):
        raise header.error("the file has no time unit")
    tracks: list[_Track] = []
    while len(tracks) < count:
        kind, size = header.take(4), int.from_bytes(header.take(4), "big")
        start = header.position
        header.take(size)
        if kind == b"MTrk":
            tracks.append(_track(_Reader(data, start, start + size, path.name)))
    at = _clock(division, [tempo for track in tracks for tempo in track.tempos])
    end = max((track.end for track in tracks), default=0)
    if at(end) > _MAX_SECONDS or (not division & 0x8000 and end // division > _MAX_BEATS):
        raise ValueError(f"{path.name}: the music is longer than {_MAX_SECONDS / 60:g} minutes")
    notes = sorted(
        (
            Note(at(start), at(stop) - at(start), pitch, velocity / 127, channel)
            for track in tracks
            for start, stop, pitch, velocity, channel in track.notes
        ),
        key=lambda note: (note.time, note.channel, note.pitch),
    )
    if not notes:
        raise ValueError(f"{path.name}: the file has no notes")
    beats, bars = _grid(division, [meter for track in tracks for meter in track.meters], end)
    return Song(tuple(notes), tuple(map(at, beats)), tuple(map(at, bars)), at(end))


def play(song: Song, instruments: Mapping[int, Instrument] | None = None) -> Audio:
    """Return the song as stereo sound. ``instruments`` gives a channel its own function of pitch and seconds.

    Other channels take a piano, a bass, a bell and a plucked string in turn, and channel 9 plays the drums.
    """
    import numpy as np

    from reelskit.sound import instruments as kit
    from reelskit.sound.mix import as_stereo
    from reelskit.sound.synth import SR

    given = dict(instruments or {})
    usual: tuple[Instrument, ...] = (kit.piano, kit.warm_bass, kit.fm_bell, kit.string)
    melodic = [channel for channel in song.channels if channel != DRUM_CHANNEL]
    chosen = {channel: usual[index % len(usual)] for index, channel in enumerate(melodic)} | given
    out = np.zeros((int(song.duration * SR) + 1, 2))
    made: dict[tuple[int, int, float], Audio] = {}
    for note in song.notes:
        length = round(max(note.length, 0.05), 3)
        key = (note.channel, note.pitch, length)
        if key not in made:
            if note.channel in chosen:
                made[key] = as_stereo(chosen[note.channel](note.pitch, length))
            else:
                made[key] = as_stereo(kit.drum(_DRUMS.get(note.pitch, "hat")))
        start = round(note.time * SR)
        sound = made[key] * note.strength
        if start + len(sound) > len(out):
            out = np.concatenate([out, np.zeros((start + len(sound) - len(out), 2))])
        out[start : start + len(sound)] += sound
    peak = float(np.abs(out).max(initial=0))
    result: Audio = out * (kit.PEAK / peak) if peak > kit.PEAK else out
    return result
