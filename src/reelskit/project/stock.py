"""Stock files in the shared assets, each with its author, link, license and date."""

from __future__ import annotations

import html
import json
import urllib.parse
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from reelskit.integrations import pexels
from reelskit.project import assets, workspace
from reelskit.schema import read_object
from reelskit.work_folder import work_folder

FOLDER = workspace.WORK / "stock"
ACCEPTED = FOLDER / "terms.json"
FOUND = FOLDER / "found.json"
LICENSE = "Pexels License"
TERMS_URL = "https://www.pexels.com/terms-of-service/"
TERMS = f"""Terms of Pexels, in short. Read the full text before you use a file: {TERMS_URL}
- Free for personal and commercial use, and you may change the files. Credit is appreciated.
- Do not sell or share a file on its own, and do not present its people or brands as if they endorse you.
- People, brands and places in a file can need their own consent. The license does not give it."""


def accepted(root: Path) -> bool:
    return (root / ACCEPTED).is_file()


def accept(root: Path) -> None:
    (root / FOLDER).mkdir(parents=True, exist_ok=True)
    content = {"terms": TERMS_URL, "accepted": date.today().isoformat()}
    (root / ACCEPTED).write_text(json.dumps(content) + "\n", encoding="utf-8")


def found_kind(root: Path, number: int) -> str | None:
    """Return the kind of a file of the last search."""
    path = root / FOUND
    kind = read_object(path).get(str(number)) if path.is_file() else None
    return kind if kind in pexels.KINDS else None


def _link(address: str, text: str) -> str:
    safe = address if address.startswith("https://") else "#"
    return f'<a href="{html.escape(safe)}">{html.escape(text)}</a>'


def sheet(root: Path, text: str, items: Sequence[pexels.Item]) -> Path:
    """Save a page with a small picture of each result, and remember their kinds for ``stock add``."""
    previews = root / FOLDER / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    cards = []
    for item in items:
        name = f"{item.kind}-{item.id}.jpg"
        (previews / name).write_bytes(pexels.fetch(item.preview)[0])
        cards.append(
            f'<figure><img src="previews/{name}" alt=""><figcaption><b>{item.id}</b> {item.width}x{item.height}<br>'
            f"{_link(item.page, item.kind)} by {_link(item.author_page, item.author)}</figcaption></figure>"
        )
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        f"<title>{html.escape(text)}</title><style>body{{font-family:sans-serif;display:flex;flex-wrap:wrap;gap:16px}}"
        "header{width:100%}figure{margin:0;width:240px}img{width:240px;height:240px;object-fit:contain}</style>"
        f"<header>{_link('https://www.pexels.com', 'Photos and videos provided by Pexels')}. "
        "Add one with <code>reels stock add ID</code>.</header>" + "".join(cards) + "</html>\n"
    )
    path = root / FOLDER / "search.html"
    path.write_text(page, encoding="utf-8")
    (root / FOUND).write_text(json.dumps({str(item.id): item.kind for item in items}) + "\n", encoding="utf-8")
    return path


def add(root: Path, item: pexels.Item) -> assets.AssetRecord:
    """Download a file into the assets of its kind and write its complete manifest entry."""
    suffix = Path(urllib.parse.urlsplit(item.file).path).suffix.lower()
    if assets.kind_of(Path(f"file{suffix}")) != item.kind:
        raise ValueError(f"Pexels gave a {item.kind} of the unknown file type '{suffix}'")
    if not item.author.strip() or not item.author_page.startswith("https://"):
        raise ValueError(f"nothing was added, because Pexels named no author or author page for this file: {item.page}")
    folder = root / workspace.ASSETS
    if any(record.source == item.page for record in assets.load_manifest(folder)):
        raise ValueError(f"nothing was added, because this Pexels file is listed already: {item.page}")
    with work_folder() as temporary:
        file = temporary / f"pexels-{item.id}{suffix}"
        file.write_bytes(pexels.fetch(item.file)[0])
        record, _ = assets.add(folder, file, item.kind, LICENSE, item.page)
    values = {"author": item.author, "author_url": item.author_page, "downloaded": date.today().isoformat()}
    return assets.note_origin(folder, record.id, values)
