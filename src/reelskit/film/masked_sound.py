"""Takes the masked words out of the finished sound of a film."""

from __future__ import annotations

from dataclasses import replace
from math import isinf
from pathlib import Path

from reelskit.film.soundtrack import Track, mix, save_sound
from reelskit.project.mask import WordMask
from reelskit.sound.loudness import analyse
from reelskit.standards import MASK_MAX_GAIN_DB, MAX_LUFS


def without_words(track: Track, mask: WordMask | None, duration: float, lufs: float, folder: Path) -> Track:
    """Return the sound of a film without its masked words.

    They leave the finished sound, so none of its parts still plays one. The rest is brought back to the loudness that
    the film had with them, because a short film gets quieter with every word that it loses. The tone comes after that,
    or the gain would raise it too. It is quieter than the film, so the rest gets louder by as much as the tone takes
    from the average. A rest that is far too quiet is only noise and stays as it is.
    """
    if mask is None or not (silence := mask.sound_filter()):
        return track
    left = analyse(track.file, track.filters, silence).integrated
    if lufs - left <= MASK_MAX_GAIN_DB:
        lost = left - analyse(track.file, track.filters, mask.sound_filter(left)).integrated
        rest = replace(track, filters=f"{track.filters},{silence}")
        track = mix([rest], duration, min(lufs + lost, MAX_LUFS), folder / "masked.wav")
    return replace(track, filters=f"{track.filters},{mask.sound_filter(lufs)}")


def save_without_words(sound: Path, mask: WordMask | None, duration: float) -> None:
    """Take the words out of a saved sound, which keeps the loudness that it has."""
    if mask is None or isinf(lufs := analyse(sound).integrated):
        return
    whole = Track(sound, "anull")
    rest = without_words(whole, mask, duration, lufs, sound.parent)
    if rest is not whole:
        masked = sound.with_name(f"new-{sound.name}")
        save_sound(["-i", str(rest.file), "-af", rest.filters], masked)
        masked.replace(sound)
