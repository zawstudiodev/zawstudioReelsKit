"""The ``phone`` command: warn when a phone speaker will lose sound."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import checks, console
from reelskit.cli.arguments import Commands
from reelskit.project.captions import clock
from reelskit.sound import phone
from reelskit.sound.phone import Loss
from reelskit.standards import PHONE_SPEAKER_CUT_HZ

SHOWN = 5
REASONS = {
    phone.LOW: f"almost all of it is below {PHONE_SPEAKER_CUT_HZ} Hz, so add higher tones or an effect with them",
    phone.CANCELLED: "the two channels cancel each other in mono, so check their phase or make the sound mono",
}


def warn(file: Path, losses: Sequence[Loss]) -> None:
    for kind, reason in REASONS.items():
        found = [loss for loss in losses if loss.kind == kind]
        if not found:
            continue
        places = ", ".join(f"{clock(loss.start)} to {clock(loss.end)}" for loss in found[:SHOWN])
        more = f" and {len(found) - SHOWN} more" if len(found) > SHOWN else ""
        worst = max(loss.decibels for loss in found)
        console.warning(
            f"a phone speaker loses sound of {file.name} at {places}{more} (up to {worst:.0f} dB): {reason}"
        )


def _phone(args: argparse.Namespace) -> int:
    file = checks.find_film(args.file)
    losses = phone.measure(file)
    warn(file, losses)
    console.provide(
        file=file,
        losses=[
            {"kind": loss.kind, "start": loss.start, "end": loss.end, "db": round(loss.decibels, 1)} for loss in losses
        ],
    )
    if not losses:
        console.success(f"a phone speaker keeps the sound of {file.name}")
    return 1 if losses else 0


def register(commands: Commands) -> None:
    command = commands.add_parser("phone", help="warn when a phone speaker will lose sound of a film or recording")
    command.add_argument("file", type=Path, help="sound or video file, or a project folder with a rendered film")
    command.set_defaults(handler=_phone)
