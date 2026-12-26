"""Messages about music that was made as long as the film."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from reelskit.cli import console
from reelskit.film.spec import ENDING

if TYPE_CHECKING:
    from reelskit.film.fit import Fitted

ALIKE_DB = 7.5
MOST_TIMES = 6


def _joins(music: Fitted) -> list[dict[str, float]]:
    """Return the second of the film of every join, and which seconds of the file meet there."""
    start = music.audio.start_s
    return [
        {
            "at_s": round(music.at + join.at, 3),
            "leave_s": round(start + join.leave, 3),
            "enter_s": round(start + join.enter, 3),
        }
        for join in music.plan.joins
    ]


def _times(music: Fitted) -> str:
    """Name the seconds of the film with a join. They are equally far apart, so many of them need only a few words."""
    seconds = [join["at_s"] for join in _joins(music)]
    if len(seconds) > MOST_TIMES:
        return f"every {seconds[1] - seconds[0]:.1f} s from {seconds[0]:.1f} to {seconds[-1]:.1f} s of the film"
    times = [f"{second:.1f}" for second in seconds]
    return f"at {' and '.join(filter(None, (', '.join(times[:-1]), times[-1])))} s of the film"


def _values(music: Fitted) -> dict[str, object]:
    return {
        "music": music.name,
        "file": music.audio.file,
        "fit": music.audio.fit,
        "from_s": round(music.audio.start_s + music.plan.start, 3),
        "joins": _joins(music),
    }


def _described(music: Fitted) -> str:
    plan, joins, file = music.plan, _joins(music), music.audio.file
    parts = []
    if plan.start:
        parts.append(f"starts at {music.audio.start_s + plan.start:.2f} s of the file")
    if joins:
        leave, enter = joins[0]["leave_s"], joins[0]["enter_s"]
        how = "jumps ahead" if enter > leave else "goes back"
        parts.append(f"{how} from {leave:.2f} to {enter:.2f} s of the file {_times(music)}")
    if music.audio.fit == ENDING:
        parts.append("ends together with the film")
    elif not joins:
        parts.append("is long enough, so nothing repeats")
    return f"{music.name}: {file} {', '.join(parts)}"


def _warn_about_joins(music: Fitted) -> None:
    plan, listen = music.plan, f"listen to it {_times(music)}"
    if not plan.steady:
        console.warning(
            f"{music.name}: {music.audio.file} has no clear beat, so every join has a "
            f"longer crossfade of {plan.crossfade:.1f} s: {listen}"
        )
    if plan.difference > ALIKE_DB:
        console.warning(
            f"{music.name}: no two places of {music.audio.file} sound alike, the best differ by "
            f"{plan.difference:.0f} dB: {listen}, or choose another track"
        )


def show_fit(music: Sequence[Fitted]) -> None:
    """Print every join with its times, so that a person can listen to it."""
    for fit in music:
        console.show(_described(fit))
        if fit.plan.times:
            _warn_about_joins(fit)
    if music:
        console.provide(fitted_music=[_values(fit) for fit in music])
