"""``reels route``: prepare a GPX or GeoJSON route for the ``route()`` block of an animated film."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery.output import replacing
from reelskit.motion import route_points
from reelskit.standards import ROUTE_HEIGHT


def prepare(args: argparse.Namespace) -> int:
    """Write the points of the route, fitted to the box, and the map credit as JSON."""
    outline = route_points.read_lines(args.outline) if args.outline else []
    data = route_points.document(route_points.read_lines(args.file), outline, args.credit, args.height)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with replacing(args.out) as target:
        target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    console.wrote(args.out)
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("route", help="prepare a GPX or GeoJSON route for the route() block of a film")
    parser.add_argument("file", type=Path, help="GPX or GeoJSON file with the route")
    parser.add_argument("--out", type=Path, required=True, help="JSON file next to the page of the film")
    parser.add_argument("--credit", required=True, help="source of the map data, always drawn, e.g. '© OpenStreetMap'")
    parser.add_argument("--outline", type=Path, help="GeoJSON file with shapes to draw under the route")
    parser.add_argument("--height", type=int, default=ROUTE_HEIGHT, help=f"height of the map (default: {ROUTE_HEIGHT})")
    parser.set_defaults(handler=prepare)
