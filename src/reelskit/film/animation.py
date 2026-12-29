"""How the texts of a text film appear and leave, drawn with the time expressions of ``drawtext``."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import accumulate
from typing import TYPE_CHECKING

from reelskit.delivery.timing import first_frame
from reelskit.standards import DEFAULT_FADE_S, MIN_READING_S, TYPED_CHARACTER_S, TYPED_WORD_S

if TYPE_CHECKING:
    from reelskit.film.scene import Scene

TYPED = {"typewriter": (r"\S", TYPED_CHARACTER_S), "words": (r"\S+", TYPED_WORD_S)}


@dataclass(frozen=True, slots=True)
class Piece:
    """One drawing of a line: all of it when ``end`` is None, else its first ``end`` characters."""

    end: int | None
    size: int
    enable: str


def _units(lines: list[str], kind: str) -> list[list[int]]:
    """Return for each line the lengths of its beginnings that a typed animation shows one after another."""
    return [[match.end() for match in re.finditer(TYPED[kind][0], line)] for line in lines]


def _length(block: Scene, kind: str, given: float | None, fade: float) -> float:
    if given is not None:
        return given
    if kind in TYPED:
        return TYPED[kind][1] * sum(map(len, _units(block.lines, kind)))
    return fade


def enter_length(block: Scene) -> float:
    """Return the seconds after the start of a text until all of it is on screen."""
    if block.enter == "none":
        return 0
    fade = block.fade_s if block.enter == "fade" else block.fade_s or DEFAULT_FADE_S
    return _length(block, block.enter, block.enter_s, fade)


def exit_length(block: Scene) -> float:
    """Return the seconds before the end of a scene in which its text leaves."""
    if block.exit == "none":
        return block.fade_out_s
    return _length(block, block.exit, block.exit_s, block.fade_out_s or block.fade_s or DEFAULT_FADE_S)


def reading_note(block: Scene) -> str | None:
    """Say that an animated text is complete for too short a time. Fine print is not read."""
    plain = block.enter == "fade" and block.exit == "none" and block.fade_s == DEFAULT_FADE_S and not block.fade_out_s
    if block.fine_print or plain or not any(line.strip() for line in block.lines):
        return None
    whole = block.end - block.start - enter_length(block) - exit_length(block)
    if whole >= MIN_READING_S - 1e-6:
        return None
    advice = "lengthen the scene, or set a shorter enter_s or exit_s"
    return f"the whole text is on screen for {max(whole, 0):.1f} s, it needs {MIN_READING_S:g} s, {advice}"


def typed_from_right(line: str) -> bool:
    """Tell if a line is written from right to left, so that typing has to keep its right edge in place."""
    strong = (kind for kind in map(unicodedata.bidirectional, line) if kind in ("L", "R", "AL"))
    return next(strong, "L") != "L"


def is_typed(block: Scene) -> bool:
    return block.enter in TYPED or block.exit in TYPED


def _ramps(block: Scene, fps: int) -> tuple[str, str]:
    """Return the progress of the entrance and of the exit, each from 0 to 1 while shown, or an empty text.

    A change of at most one frame would only hide that frame, so it is left out.
    """
    coming, going = enter_length(block), exit_length(block)
    enter = f"clip((t-{block.start:g})/{coming:g}\\,0\\,1)" if block.enter not in TYPED and coming * fps > 1 else ""
    leave = f"clip(({block.end:g}-t)/{going:g}\\,0\\,1)" if block.exit not in TYPED and going * fps > 1 else ""
    return enter, leave


def alpha(block: Scene, fps: int) -> str:
    ramps = [ramp for ramp in _ramps(block, fps) if ramp]
    if not ramps:
        return ""
    return f":alpha={ramps[0] if len(ramps) == 1 else f'min({ramps[0]}\\,{ramps[1]})'}"


def top(block: Scene, fps: int, y: int, size: int) -> str:
    """Return the top of a line drawn at ``size``, as a number or as an expression of the time."""
    enter, leave = _ramps(block, fps)
    result = str(y + round((block.size - size) / 2))
    if block.enter == "slide-up" and enter:
        result += f"+{block.size}*pow(1-{enter}\\,2)"
    if block.exit == "slide-up" and leave:
        result += f"-{block.size}*pow(1-{leave}\\,2)"
    return result


def _size(block: Scene, fps: int, frame: int) -> int:
    """Return the font size of a frame. ffmpeg 8 crashes when ``drawtext`` changes its size, so each size is its own
    filter.
    """
    moment, done = frame / fps, 1.0
    if block.enter == "pop" and (coming := enter_length(block)) * fps > 1:
        done = min(done, (moment - block.start) / coming)
    if block.exit == "pop" and (going := exit_length(block)) * fps > 1:
        done = min(done, (block.end - moment) / going)
    done = max(done, 0.0)
    back = 1 + 2.7 * (done - 1) ** 3 + 1.7 * (done - 1) ** 2
    return round(block.size * (0.6 + 0.4 * back))


def _moments(begin: float, length: float, total: int) -> list[float]:
    return [begin + length * (number + 1) / max(total, 1) for number in range(total)]


def pieces(block: Scene, fps: int, hold: int | None = None) -> Iterator[list[Piece]]:
    """Yield for each line of a text what to draw and in which frames.

    A typed text appears from its first line to its last one and is erased the other way round.
    """
    first, last = first_frame(block.start, fps), max(first_frame(block.end, fps), hold or 0)
    typed_in, typed_out = block.enter in TYPED, block.exit in TYPED
    if not typed_in and not typed_out:
        units = [[len(line)] for line in block.lines]
    else:
        units = _units(block.lines, block.enter if typed_in else block.exit)
    total = sum(map(len, units))
    begin = [first] * total
    end = [last] * total
    if typed_in:
        begin = [first_frame(moment, fps) for moment in _moments(block.start, enter_length(block), total)]
    if typed_out:
        going = exit_length(block)
        moments = _moments(block.end - going - going / max(total, 1), going, total)[::-1]
        end = [first_frame(moment, fps) for moment in moments]
    sizes = {frame: _size(block, fps, frame) for frame in range(first, last)}
    offsets = accumulate(map(len, units), initial=0)
    for line, offset in zip(units, offsets, strict=False):
        states: dict[tuple[int | None, int], list[list[int]]] = {}
        for frame, size in sizes.items():
            count = sum(begin[unit] <= frame < end[unit] for unit in range(offset, offset + len(line)))
            if not count:
                continue
            runs = states.setdefault((None if count == len(line) else line[count - 1], size), [])
            if runs and runs[-1][1] == frame:
                runs[-1][1] = frame + 1
            else:
                runs.append([frame, frame + 1])
        yield [Piece(length, size, "+".join(_window(*run) for run in runs)) for (length, size), runs in states.items()]


def _window(first: int, after: int) -> str:
    return f"gte(n\\,{first})*lt(n\\,{after})"
