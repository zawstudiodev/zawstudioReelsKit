"""The ``voice-clean`` command: less noise in a voice recording, in a new file."""

from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.file_type import require_type
from reelskit.sound import voice
from reelskit.standards import VOICE_CLEAN_FLOOR_DB, VOICE_REDUCTION_DB


def _default_out(source: Path) -> Path:
    ending = source.suffix if source.suffix.lower() in voice.PICTURE_TYPES else ".wav"
    return source.with_name(f"{source.stem}-clean{ending}")


def _voice_clean(args: argparse.Namespace) -> int:
    source: Path = args.file
    if not source.is_file():
        raise FileNotFoundError(f"no such file: {source}")
    out: Path = args.out or _default_out(source)
    wanted = ".wav" if out.suffix.lower() == ".wav" else _default_out(source).suffix.lower()
    require_type(out, wanted)
    if out.exists() and (not args.out or out.samefile(source)):
        raise ValueError(f"{out} already exists, choose another name with --out")
    if args.model and not args.model.is_file():
        raise FileNotFoundError(f"no such file: {args.model}")
    before, after = voice.clean(source, out, args.strength, args.model)
    if before.noise <= VOICE_CLEAN_FLOOR_DB:
        console.show("The recording is already clean, so no noise was reduced.")
    console.show(f"noise in pauses: {before.noise:.1f} dB before, {after.noise:.1f} dB after")
    console.show(f"voice: {before.voice:.1f} dB before, {after.voice:.1f} dB after")
    console.provide(noise_before_db=round(before.noise, 1), noise_after_db=round(after.noise, 1))
    console.success(f"the cleaned recording is in {out}")
    return 0


def register(commands: Commands) -> None:
    clean = commands.add_parser("voice-clean", help="reduce the noise of a voice recording and keep the original")
    clean.add_argument("file", type=Path, help="a sound file or a video with a voice")
    clean.add_argument("--out", type=Path, help="new file (default: <name>-clean next to the recording)")
    clean.add_argument("--strength", choices=VOICE_REDUCTION_DB, default="normal", help="how much noise to take away")
    clean.add_argument("--model", type=Path, help="an RNNoise model (.rnnn) that you downloaded, for stronger cleaning")
    clean.set_defaults(handler=_voice_clean)
