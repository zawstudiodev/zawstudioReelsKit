from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.delivery import metadata
from reelskit.project.captions import clock

HEADERS = ("field", "value")
SHOWN_TAGS = {"title": "title", "artist": "author", "description": "description", "date": "date"}


def _stream(data: dict[str, Any], kind: str) -> dict[str, Any] | None:
    return next((stream for stream in data.get("streams", ()) if stream.get("codec_type") == kind), None)


def facts(data: dict[str, Any], size: int) -> dict[str, Any]:
    """Return the format, the tags and the source project of a file, without its path."""
    container = data.get("format", {})
    tags = {name.lower(): value for name, value in container.get("tags", {}).items()}
    found: dict[str, Any] = {"format": container.get("format_long_name", ""), "size_mb": round(size / 1e6, 1)}
    if "duration" in container:
        found["length_s"] = round(float(container["duration"]), 2)
    if video := _stream(data, "video"):
        top, bottom = map(int, video["avg_frame_rate"].split("/"))
        found |= {"video": video["codec_name"], "width": video["width"], "height": video["height"]}
        found["fps"] = round(top / bottom, 3) if bottom else 0
    if sound := _stream(data, "audio"):
        found["sound"] = sound["codec_name"]
        if (language := sound.get("tags", {}).get("language", "und")) != "und":
            found["language"] = language
    found["tags"] = {name: tags[source] for source, name in SHOWN_TAGS.items() if source in tags}
    comment = tags.get("comment", "")
    found["project"] = (
        comment.removeprefix(metadata.PROJECT_MARK) if comment.startswith(metadata.PROJECT_MARK) else None
    )
    found["chapters"] = [
        {"start_s": round(float(chapter["start_time"]), 3), "title": chapter.get("tags", {}).get("title", "")}
        for chapter in data.get("chapters", ())
    ]
    return found


def _rows(found: dict[str, Any]) -> list[tuple[str, str]]:
    plain = {name: value for name, value in found.items() if name not in ("tags", "project", "chapters")}
    rows = [(name, str(value)) for name, value in (plain | found["tags"]).items()]
    rows.append(("source project", found["project"] or "not written into the file"))
    rows += [("chapter", f"{clock(chapter['start_s'])} {chapter['title']}") for chapter in found["chapters"]]
    return rows


def _info(args: argparse.Namespace) -> int:
    found = facts(metadata.read(args.file), args.file.stat().st_size)
    console.show(console.table(HEADERS, _rows(found)), **found)
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("info", help="show the format, the tags and the source project of a film file")
    command.add_argument("file", type=Path)
    command.set_defaults(handler=_info)
