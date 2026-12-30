"""Prints where a fitted track was joined, so that a person can listen to those places."""

from __future__ import annotations

from pathlib import Path

from reelskit.cli import console
from reelskit.film.spec import FilmSpec
from reelskit.sound import fit


def show(spec: FilmSpec, root: Path) -> None:
    for name, audio in spec.sounds.items():
        if not audio.fit:
            continue
        found = fit.plan((root / audio.file).resolve(), audio.start_s, spec.duration_s, audio.fit)
        if not found.has_beat:
            console.warning(f"{name} has no clear beat, so its joins fade over {found.join_s:g} s. Listen to them")
        first = audio.start_s + found.pieces[0][0]
        console.show(f"{name} starts at second {first:.2f} of its file and has {len(found.joins)} joins")
        for at, leaves, enters in found.joins:
            left, entered = leaves + audio.start_s, enters + audio.start_s
            console.show(f"  at {at:.2f} s of the film: second {left:.2f} of the file goes on at {entered:.2f}")
