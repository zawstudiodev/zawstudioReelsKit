"""Check the entries in site/gallery/ and write site/gallery.html. It renders and publishes nothing."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

from reelskit import standards

SITE = Path(__file__).resolve().parents[1] / "site"
ENGINES = ("ffmpeg", "motion", "remotion")
LICENSED = ("music", "fonts", "pictures")
TEXT_FIELDS = ("title", "author", "engine", "source", "preview")
HOWTO = "https://github.com/zawstudiodev/zawstudioReelsKit/blob/master/site/gallery/README.md"

PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'">
  <title>Gallery: ZAWStudio Reels Kit</title>
  <style>
    :root {{ color-scheme: dark; }}
    body {{ margin: 0 auto; max-width: 960px; padding: 32px 24px; font-family: system-ui, sans-serif;
      background: #0b0b0f; color: #f4f4f6; line-height: 1.5; }}
    a {{ color: #ffb703; }}
    ul {{ list-style: none; padding: 0; display: grid; gap: 24px;
      grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); }}
    li {{ background: #15151d; border-radius: 14px; padding: 16px; }}
    img {{ width: 100%; height: auto; aspect-ratio: 9 / 16; object-fit: contain; border-radius: 8px; }}
    h2 {{ font-size: 1.05rem; margin: 12px 0 4px; }}
    p {{ margin: 4px 0; color: #a0a0ad; font-size: 0.9rem; }}
  </style>
</head>
<body>
  <p><a href="index.html">ZAWStudio Reels Kit</a></p>
  <h1>Gallery</h1>
  <p>Films made with the kit. Each preview is short and silent.
    <a href="{howto}">Add your film</a>.</p>
  <ul>
{items}
  </ul>
</body>
</html>
"""

ITEM = """    <li>
      <img src="gallery/previews/{preview}" alt="Preview of {title}" loading="lazy">
      <h2>{title}</h2>
      <p>Engine: {engine} · Length: {length_s} s · By {author}</p>
      <p>Music: {music}<br>Fonts: {fonts}<br>Pictures: {pictures}</p>
      <p><a href="{source}" rel="nofollow noopener">Source</a></p>
    </li>"""


def _filled(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def problems(entry: object, previews: Path) -> list[str]:
    if not isinstance(entry, dict):
        return ["the entry must be a JSON object"]
    found = [f"`{name}` must be a text" for name in TEXT_FIELDS if not _filled(entry.get(name))]
    if found:
        return found
    if entry["engine"] not in ENGINES:
        found.append(f"`engine` must be one of {', '.join(ENGINES)}")
    length = entry.get("length_s")
    if isinstance(length, bool) or not isinstance(length, int | float) or length <= 0:
        found.append("`length_s` must be a number above 0")
    if not entry["source"].startswith("https://"):
        found.append("`source` must be an https link")
    if entry.get("consent") is not True:
        found.append("`consent` must be true: the author agrees to show the film")
    licenses = entry.get("licenses")
    for name in LICENSED:
        if not isinstance(licenses, dict) or not _filled(licenses.get(name)):
            found.append(f'`licenses.{name}` is missing, write "none" if the film has no {name}')
    preview = entry["preview"]
    file = previews / preview
    if Path(preview).name != preview or not preview.endswith(".webp"):
        found.append("`preview` must be the name of a .webp file in previews/")
    elif not file.is_file():
        found.append(f"the preview {preview} is missing")
    elif file.stat().st_size > standards.GALLERY_MAX_PREVIEW_BYTES:
        found.append(f"the preview is larger than {standards.GALLERY_MAX_PREVIEW_BYTES} bytes")
    return found


def load(gallery: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Return the good entries, sorted by file name, and the problems of the others."""
    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    used: set[str] = set()
    for path in sorted(gallery.glob("*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            errors.append(f"{path.name}: not a JSON file")
            continue
        found = problems(entry, gallery / "previews")
        errors += [f"{path.name}: {text}" for text in found]
        if not found:
            entries.append(entry)
            used.add(entry["preview"])
    if not errors:
        errors += [
            f"previews/{path.name}: no entry uses this file"
            for path in sorted((gallery / "previews").glob("*"))
            if path.name not in used
        ]
    return entries, errors


def page(entries: list[dict[str, Any]]) -> str:
    items = []
    for entry in entries:
        values = {**entry, **entry["licenses"]}
        items.append(ITEM.format_map({name: html.escape(str(value)) for name, value in values.items()}))
    return PAGE.format(items="\n".join(items), howto=HOWTO)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the entries and the page, write nothing")
    args = parser.parse_args()
    entries, errors = load(SITE / "gallery")
    target = SITE / "gallery.html"
    if not errors and args.check and (not target.is_file() or target.read_text(encoding="utf-8") != page(entries)):
        errors.append("gallery.html is old, run: python scripts/gallery.py")
    for text in errors:
        print(text, file=sys.stderr)
    if errors:
        return 1
    if not args.check:
        target.write_text(page(entries), encoding="utf-8", newline="\n")
    print(f"{len(entries)} entries are correct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
