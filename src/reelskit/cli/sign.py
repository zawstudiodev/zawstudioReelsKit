from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery import settings, sign
from reelskit.project import ai_label


def _sign(args: argparse.Namespace) -> int:
    film: Path = args.film
    project: Path | None = args.project
    with_ai = False
    if project:
        engine = settings.engine_file(project)
        if engine is None:
            raise ValueError(f"{project} has no film file, give the project folder of this film")
        with_ai = bool(ai_label.materials(engine, Path.cwd()))
    target = sign.sign(sign.find_tool(), film, args.cert, args.key, args.alg, with_ai, Path.cwd())
    console.wrote(target)
    console.provide(signed=target, ai_material=with_ai)
    console.success(f"signed {target}. Check it with a C2PA tool that did not sign it before you rely on it")
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("sign", help="add Content Credentials (C2PA) to a film with your own certificate")
    parser.add_argument("film", type=Path, help="finished film, a signed copy is written next to it")
    parser.add_argument("--cert", type=Path, required=True, help="your certificate chain (PEM), outside this folder")
    parser.add_argument("--key", type=Path, required=True, help="your private key (PEM), outside this folder")
    parser.add_argument("--alg", choices=sign.ALGORITHMS, default=sign.ALGORITHMS[0], help="algorithm of the key")
    parser.add_argument("--project", type=Path, help="project of the film, to mark its AI material")
    parser.set_defaults(handler=_sign)
