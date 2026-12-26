from __future__ import annotations

import argparse
import re
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from reelskit import download
from reelskit.cli import console
from reelskit.cli.arguments import Commands, positive
from reelskit.delivery import picture_grid
from reelskit.delivery.file_type import require_type
from reelskit.integrations import pexels
from reelskit.project import stock
from reelskit.project.assets import MANIFEST_NAME, AssetRecord
from reelskit.project.workspace import ASSETS, STOCK

ANY = "any"
SHEET_TYPE = ".jpg"
MAX_PREVIEW_BYTES = 10 * download.MEGABYTE
MAX_NAME = 60
WORDS = {pexels.PHOTO: "photos", pexels.VIDEO: "clips"}


def _agreed(yes: bool) -> bool:
    """Show the terms before the first request to the library and ask for a yes."""
    root = Path.cwd()
    if stock.terms_seen(root):
        return True
    console.show(pexels.TERMS)
    question = f"Do you agree to the terms of {pexels.NAME}?"
    if not yes and not console.confirmed(question, "nothing was downloaded"):
        console.show("Nothing was downloaded. Answer y or add --yes when you agree to the terms.")
        return False
    stock.remember_terms(root)
    return True


def _id(item: pexels.Item) -> stock.StockId:
    return stock.StockId(item.kind, item.number)


def _table(items: Mapping[int, pexels.Item]) -> str:
    rows = [
        [
            str(number),
            str(_id(item)),
            f"{item.width}x{item.height}",
            f"{item.seconds} s" if item.seconds else "",
            item.author,
            item.title,
        ]
        for number, item in items.items()
    ]
    return console.table(("No.", "ID", "Size", "Length", "Author", "Title"), rows)


def _load_previews(items: Mapping[int, pexels.Item], folder: Path) -> dict[int, Path]:
    pictures = {}
    for number, item in items.items():
        picture = folder / f"{number}.jpg"
        try:
            download.save(item.preview, picture, MAX_PREVIEW_BYTES)
        except download.DownloadError as error:
            console.warning(f"no preview of {_id(item)}: {error}")
        else:
            pictures[number] = picture
    return pictures


def _save_sheet(items: Mapping[int, pexels.Item], out: Path) -> None:
    if shutil.which("ffmpeg") is None:
        console.warning("ffmpeg not found in PATH, so there is no contact sheet")
        return
    with tempfile.TemporaryDirectory() as folder:
        if pictures := _load_previews(items, Path(folder)):
            picture_grid.save_grid(pictures, out)
            console.success(f"saved the contact sheet: {out}")


def _sheet_file(args: argparse.Namespace) -> Path:
    name = re.sub(r"[^\w-]+", "-", args.words.lower()).strip("-")[:MAX_NAME] or "search"
    page = f"-{args.page}" if args.page > 1 else ""
    return STOCK / f"{name}-{args.kind}{page}{SHEET_TYPE}"


def _values(item: pexels.Item) -> dict[str, object]:
    return {
        "id": str(_id(item)),
        "kind": item.kind,
        "title": item.title,
        "author": item.author,
        "link": item.link,
        "width": item.width,
        "height": item.height,
        "seconds": item.seconds,
    }


def _show(args: argparse.Namespace, items: Mapping[int, pexels.Item], total: int) -> None:
    first, last = min(items), max(items)
    console.show(f"{WORDS[args.kind].capitalize()} from {pexels.NAME}, {pexels.SITE}: {first} to {last} of {total}")
    console.show(_table(items), total=total, results=[_values(item) for item in items.values()])


def _search(args: argparse.Namespace) -> int:
    out = args.out or _sheet_file(args)
    require_type(out, SHEET_TYPE)
    token = pexels.key()
    if not _agreed(args.yes):
        return 1
    orientation = "" if args.orientation == ANY else args.orientation
    found = pexels.search(token, args.words, args.kind, orientation, args.page)
    if not found.items:
        console.warning(f"{pexels.NAME} found no {WORDS[args.kind]} here, try other words or --orientation {ANY}")
        console.provide(total=found.total, results=[])
        return 0
    items = dict(enumerate(found.items, 1 + (args.page - 1) * pexels.PER_PAGE))
    _show(args, items, found.total)
    _save_sheet(items, out)
    console.show(f"Save one with its author and license: reels stock add {_id(found.items[0])}")
    return 0


def _report(record: AssetRecord, state: str) -> None:
    console.success(f"{state}: {(ASSETS / record.path).as_posix()}")
    console.provide(entry=record.to_dict())


def _add(args: argparse.Namespace) -> int:
    wanted, assets = stock.read_id(args.id), Path.cwd() / ASSETS
    if record := stock.find_saved(assets, wanted):
        _report(record, f"{wanted.kind} saved earlier")
        return 0
    token = pexels.key()
    if not _agreed(args.yes):
        return 1
    item, original = pexels.find(token, wanted.kind, wanted.number)
    record = stock.add(assets, item, original)
    _report(record, f"{wanted.kind} saved")
    console.wrote(ASSETS / MANIFEST_NAME)
    size, host = f"{original.width}x{original.height}", urlsplit(pexels.SITE).hostname
    console.success(f"source of the {wanted.kind}: {item.author} on {host}, {size}, {record.license}, {item.link}")
    return 0


def _register_search(actions: Commands) -> None:
    search = actions.add_parser("search", help="look for photos or clips and save a contact sheet of the results")
    search.add_argument("words", help='what to look for, in English, such as "coffee"')
    search.add_argument("--source", choices=("pexels",), default="pexels", help="library (default: pexels)")
    search.add_argument("--kind", choices=tuple(WORDS), default=pexels.VIDEO, help="default: video")
    search.add_argument(
        "--orientation", choices=(*pexels.ORIENTATIONS, ANY), default="portrait", help="default: portrait"
    )
    search.add_argument("--page", type=positive, default=1, help="a later page of the results")
    search.add_argument("--out", type=Path, help="JPG file for the contact sheet (default: in work/stock)")
    search.set_defaults(handler=_search)


def register(commands: Commands) -> None:
    group = commands.add_parser("stock", help="photos and clips from a free library, saved with author and license")
    actions = group.add_subparsers(dest="action", required=True)
    _register_search(actions)
    add = actions.add_parser("add", help="download one photo or clip to work/assets")
    add.add_argument("id", help="ID from the search or the address of the page on pexels.com")
    add.set_defaults(handler=_add)
    for action in actions.choices.values():
        action.add_argument("--yes", action="store_true", help="you read the terms of the library and agree to them")
