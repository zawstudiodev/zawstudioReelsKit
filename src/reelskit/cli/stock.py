from __future__ import annotations

import argparse
from pathlib import Path

from reelskit import standards
from reelskit.cli import console, history
from reelskit.cli.arguments import Commands
from reelskit.integrations import pexels
from reelskit.integrations.tokens import load_token
from reelskit.project import assets, stock, workspace


def _client(args: argparse.Namespace) -> pexels.Client:
    """Read the key, then show the terms before the first request."""
    client = pexels.Client(load_token(args.source))
    root = Path.cwd()
    if not stock.accepted(root):
        console.required(stock.TERMS)
        if not args.yes and not console.confirmed("Accept these terms?", "nothing was downloaded"):
            raise ValueError("the terms of Pexels were not accepted, so nothing was downloaded")
        stock.accept(root)
    return client


def _limit(client: pexels.Client) -> None:
    if client.remaining is not None:
        console.show(f"requests left this month: {client.remaining}")
        console.provide(requests_left=client.remaining)


def _search(args: argparse.Namespace) -> int:
    if not 1 <= args.count <= standards.STOCK_MAX_RESULTS:
        raise ValueError(f"--count must be from 1 to {standards.STOCK_MAX_RESULTS}, not {args.count}")
    client = _client(args)
    items = client.search(args.kind, args.text, args.count)
    if not items:
        console.show("no stock files were found")
        return 0
    rows = [(str(item.id), f"{item.width}x{item.height}", item.author, item.page) for item in items]
    console.show(console.table(("id", "size", "author", "page"), rows))
    path = stock.sheet(Path.cwd(), args.text, items)
    console.success(f"saved the contact sheet: {path.relative_to(Path.cwd()).as_posix()}")
    console.provide(results=[{"id": item.id, "kind": item.kind, "page": item.page} for item in items])
    _limit(client)
    return 0


def _add(args: argparse.Namespace) -> int:
    kind = args.kind or stock.found_kind(Path.cwd(), args.id)
    if kind is None:
        raise ValueError(f"the last search has no file {args.id}, add --kind photo or --kind video")
    client = _client(args)
    record = stock.add(Path.cwd(), client.get(kind, args.id))
    console.wrote(workspace.ASSETS / record.path)
    console.wrote(workspace.ASSETS / assets.MANIFEST_NAME)
    console.provide(entry=record.to_dict())
    console.success(f"added {(workspace.ASSETS / record.path).as_posix()} with the id {record.id}")
    history.record("assets_added", count=1)
    _limit(client)
    return 0


def register(commands: Commands) -> None:
    group = commands.add_parser("stock", help="search free stock photos and videos, and add them with their license")
    actions = group.add_subparsers(dest="action", required=True)
    search = actions.add_parser("search", help="find files and save a contact sheet of them")
    search.add_argument("text", help="what to look for")
    search.add_argument("--kind", choices=pexels.KINDS, default="photo", help="kind of file (default: photo)")
    search.add_argument("--count", type=int, default=standards.STOCK_RESULTS, help="number of results")
    search.set_defaults(handler=_search)
    add = actions.add_parser("add", help="download one file to work/assets and write its manifest entry")
    add.add_argument("id", type=int, help="number of the file")
    add.add_argument("--kind", choices=pexels.KINDS, help="kind of the file (default: as in the last search)")
    add.set_defaults(handler=_add)
    for action in (search, add):
        action.add_argument("--source", choices=("pexels",), default="pexels", help="stock library (default: pexels)")
        action.add_argument("--yes", action="store_true", help="accept the terms of the library without a question")
