"""The ``qr`` command: a QR code made on this computer, and an ending scene that shows it."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from reelskit.cli import console
from reelskit.cli.arguments import Commands, positive
from reelskit.delivery import qr
from reelskit.delivery.output import replacing
from reelskit.project.scaffold import path_from_run_folder
from reelskit.schema import read_object
from reelskit.standards import ENDING_QR_WIDTH, ENDING_S, QR_MIN_MODULE_PX, QR_SIZE


def _save(address: str, out: Path, size: int) -> None:
    kind = out.suffix.lower()
    if kind not in (".svg", ".png"):
        raise ValueError(f"--out must be an SVG or PNG file, not '{out.name}'")
    grid = qr.matrix(address)
    content = qr.svg(grid, size).encode() if kind == ".svg" else qr.png(grid, size)
    out.parent.mkdir(parents=True, exist_ok=True)
    with replacing(out) as target:
        target.write_bytes(content)


def read_back(picture: Path) -> list[str]:
    """Return the texts of the codes that the program ``zbarimg`` finds in a picture."""
    program = shutil.which("zbarimg")
    if program is None:
        raise RuntimeError("reading a code back needs the program zbarimg (ZBar), install it or test with a phone")
    if not picture.is_file():
        raise FileNotFoundError(f"no such file: {picture}")
    command = [program, "--quiet", "--raw", str(picture.resolve())]
    result = subprocess.run(command, capture_output=True, check=False)
    return result.stdout.decode("utf-8", "replace").splitlines()


def ending_scene(start: float, sentence: str, address: str, code: str, logo: str | None) -> dict[str, Any]:
    """Return a scene of ``film.json`` with a sentence, the address, the code and, when given, a logo."""
    images = [{"file": logo, "x": 390, "y": 300, "w": 300}] if logo else []
    images.append({"file": code, "x": (1080 - ENDING_QR_WIDTH) // 2, "y": 980, "w": ENDING_QR_WIDTH})
    texts = [
        {"text": sentence, "y": 680, "size": 72, "fit": True},
        {"text": address, "y": 840, "size": 48, "fit": True},
    ]
    return {"name": "ending", "start": start, "end": start + ENDING_S, "texts": texts, "images": images}


def _ending(args: argparse.Namespace) -> None:
    project: Path = args.ending
    if not args.sentence:
        raise ValueError("--ending needs --sentence")
    code = project / "assets" / "qr.png"
    modules = qr.modules(args.text)
    if ENDING_QR_WIDTH / modules < QR_MIN_MODULE_PX:
        raise ValueError("the address is too long for a code that a phone reads from the film, use a shorter one")
    _save(args.text, code, modules * (ENDING_QR_WIDTH // modules) * 2)
    console.wrote(code)
    logo = path_from_run_folder(args.logo) if args.logo else None
    shown = path_from_run_folder(code)
    if (project / "data" / "film.json").is_file():
        start = read_object(project / "data" / "film.json").get("duration_s", 0)
        scene = ending_scene(start, args.sentence, args.text, shown, logo)
        print(f"Add this scene to data/film.json and set duration_s to {scene['end']:g}:")
        console.show(json.dumps(scene, indent=2, ensure_ascii=False), scene=scene)
        return
    settings = {"heading": args.sentence, "action": args.text, "text": "", "qr": f"/{shown}"}
    settings |= {"logo": f"/{logo}"} if logo else {}
    print("Run `reels blocks add ending` for this project, then use in film/film.js:")
    console.show(f"endingBlock(stage, {json.dumps(settings, ensure_ascii=False)})", block=settings)


def _qr(args: argparse.Namespace) -> int:
    if not (args.out or args.ending or args.read_back):
        raise ValueError("say what to do: --out, --ending or --read-back")
    if args.out:
        _save(args.text, args.out, args.size)
        console.success(f"saved a code that holds exactly {args.text}: {args.out}")
    if args.ending:
        _ending(args)
    if args.read_back:
        found = read_back(args.read_back)
        console.provide(codes_read=found)
        if args.text not in found:
            console.warning(f"the code was not read from {args.read_back}, found: {', '.join(found) or 'nothing'}")
            return 1
        console.success(f"zbarimg reads exactly {args.text} from {args.read_back}")
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("qr", help="make a QR code without an online service, or an ending scene with it")
    command.add_argument("text", help="the address that the code holds, at most 106 bytes")
    command.add_argument("--out", type=Path, help="SVG or PNG file of the code")
    command.add_argument("--size", type=positive, default=QR_SIZE, help=f"side in pixels (default: {QR_SIZE})")
    command.add_argument("--ending", type=Path, metavar="PROJECT", help="make an ending scene for this project")
    command.add_argument("--sentence", help="with --ending, one sentence over the address")
    command.add_argument("--logo", type=Path, help="with --ending, a logo picture")
    command.add_argument("--read-back", type=Path, metavar="PICTURE", help="read the code from a frame with zbarimg")
    command.set_defaults(handler=_qr)
