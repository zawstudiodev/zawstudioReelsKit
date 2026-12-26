"""Saves photos and clips of a free library in the shared assets, with their author, link, license and date."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import NamedTuple

from reelskit import download
from reelskit.integrations import pexels
from reelskit.project.assets import FOLDERS, AssetRecord, load_manifest, put_records, sha256_file
from reelskit.project.workspace import STOCK
from reelskit.schema import read_object

TERMS_FILE = STOCK / "terms.json"
LICENSE = "Pexels License"
MAX_BYTES = {pexels.PHOTO: 100 * download.MEGABYTE, pexels.VIDEO: 2048 * download.MEGABYTE}
_KIND = f"(?P<kind>{pexels.PHOTO}|{pexels.VIDEO})"
_ID = re.compile(rf"pexels-{_KIND}-(?P<number>\d{{1,18}})")
_PAGE = re.compile(rf"https://www\.pexels\.com/(?:[\w-]+/)?{_KIND}/(?:[^/?#]*-)?(?P<number>\d{{1,18}})/?(?:[?#].*)?")


class StockId(NamedTuple):
    """Photos and clips have separate numbers, so an ID names the kind too."""

    kind: str
    number: int

    def __str__(self) -> str:
        return f"pexels-{self.kind}-{self.number}"


def read_id(text: str) -> StockId:
    """Accept the ID from a search and the address of a page on pexels.com."""
    found = _ID.fullmatch(text.strip()) or _PAGE.fullmatch(text.strip())
    if found is None:
        raise ValueError(f"'{text}' is not an ID from `reels stock search`, such as pexels-video-1234")
    return StockId(found["kind"], int(found["number"]))


def terms_seen(root: Path) -> bool:
    """Tell if a person agreed to the terms that the kit knows. New terms are shown again."""
    path = root / TERMS_FILE
    seen = read_object(path).get(pexels.NAME) if path.is_file() else None
    return isinstance(seen, dict) and seen.get("last_changed") == pexels.TERMS_UPDATED


def remember_terms(root: Path) -> None:
    path = root / TERMS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = {pexels.NAME: {"last_changed": pexels.TERMS_UPDATED, "agreed_on": date.today().isoformat()}}
    path.write_text(json.dumps(seen, indent=2) + "\n", encoding="utf-8")


def find_saved(assets: Path, wanted: StockId) -> AssetRecord | None:
    """Look for an earlier download, also after its file got another name."""
    for record in load_manifest(assets):
        source = _PAGE.fullmatch(record.source)
        if source and StockId(source["kind"], int(source["number"])) == wanted and (assets / record.path).is_file():
            return record
    return None


def _entry(file: Path, path: str, item: pexels.Item) -> AssetRecord:
    title = {"title": item.title} if item.title else {}
    details = {"author": item.author, "author_link": item.author_link, "downloaded": date.today().isoformat()}
    return AssetRecord("", item.kind, path, sha256_file(file), LICENSE, item.link, extra=title | details)


def add(assets: Path, item: pexels.Item, original: pexels.Original) -> AssetRecord:
    """Download the file and write its entry in the manifest. A file without an entry does not stay."""
    path = f"{FOLDERS.get(item.kind, item.kind)}/pexels-{item.number}{original.file_type}"
    target = assets / path
    if target.exists():
        raise FileExistsError(f"{path} is there already without a link to {pexels.NAME} in its entry, rename it first")
    download.save(original.address, target, MAX_BYTES[item.kind])
    try:
        return put_records(assets, [_entry(target, path, item)])[0]
    except BaseException:
        target.unlink(missing_ok=True)
        raise
