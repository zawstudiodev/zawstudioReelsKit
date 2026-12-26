from __future__ import annotations

import importlib.util
import json
import struct
import sys
import unittest
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

from reelskit.film.guide_files import GuideFiles
from reelskit.film.screen_zoom import ZoomFile
from reelskit.film.spec import FilmSpec
from reelskit.film.subject_path import ReframeFile
from reelskit.project.design_tokens import EXTENSION
from reelskit.project.workspace import THEME
from reelskit.schema import build

ROOT = Path(__file__).resolve().parents[1]
FONT = "fonts/Main.ttf"
SCREEN = "screen.mp4"


def film_spec(**changes: Any) -> FilmSpec:
    data: dict[str, Any] = {
        "duration_s": 15,
        "fps": 30,
        "size": [1080, 1920],
        "background": "#0B0B0F",
        "font": FONT,
        "scenes": [
            {"start": 0, "end": 4, "text": "ZAWStudio", "size": 120, "y": 800},
            {"start": 4, "end": 10, "text": "Service 1", "size": 90, "y": 900},
        ],
    }
    return FilmSpec.from_dict(data | changes)


def scene(**changes: Any) -> dict[str, Any]:
    return {"start": 0, "end": 2, "text": "A"} | changes


def zoomed_film(*scenes: dict[str, Any], file: str = SCREEN, **marks: Sequence[Mapping[str, float]]) -> FilmSpec:
    """Return a film with the marks of one recording in its ``zoom.json``."""
    entry = {"file": file} | {name: list(places) for name, places in marks.items()}
    return _guided_film(scenes, GuideFiles(build(ZoomFile, {"clips": [entry]}, "zoom.json"), ReframeFile(())))


def followed_film(*scenes: dict[str, Any], file: str = SCREEN, **entry: Sequence[object]) -> FilmSpec:
    """Return a film with the path of one subject in its ``reframe.json``."""
    path = build(ReframeFile, {"clips": [{"file": file} | entry]}, "reframe.json")
    return _guided_film(scenes, GuideFiles(ZoomFile(()), path))


def _guided_film(scenes: Sequence[dict[str, Any]], guides: GuideFiles) -> FilmSpec:
    spec = film_spec(scenes=list(scenes))
    return replace(spec, scenes=tuple(scene.guided(guides) for scene in spec.scenes))


def zoom_point(time: float, **changes: float) -> dict[str, float]:
    return {"time": time, "x": 0.5, "y": 0.5, "zoom": 2} | changes


def film_with_shared_files(root: Path) -> tuple[dict[str, Any], list[str]]:
    """Save a file of every kind that a text film can use, and return its ``film.json`` and the names of the files."""
    shared = ["fonts/title.ttf", "brand/logo.png", "fonts/text.ttf", "fonts/block.ttf", "fonts/captions.ttf"]
    shared += ["spoken.json", "voice/voice.wav", "music/song.mp3", "video/walk.mp4"]
    names = [THEME.as_posix(), *(f"work/assets/{name}" for name in shared)]
    theme, title, logo, text, block, small, captions, voice, music, clip = names
    for name in names:
        touch(root / name)
    touch(root / captions, b"[]")
    font = {"$type": "fontFamily", "$value": "Title", "$extensions": {EXTENSION: {"file": title}}}
    look = {"font": {"title": font}, "logo": {"$extensions": {EXTENSION: {"file": logo}}}}
    touch(root / theme, json.dumps(look).encode())
    blocks = [{"text": "Zawsze", "font": "brand.title"}, {"text": "blisko", "font": block}]
    film = {
        "duration_s": 5,
        "size": [1080, 1920],
        "background": "#000000",
        "font": text,
        "logo": "brand.logo",
        "voice": {"file": voice},
        "music": {"file": music},
        "captions": {"file": captions, "font": small},
        "scenes": [scene(text="", texts=blocks, clip={"file": clip}, logo={"x": 90, "y": 300, "w": 200})],
    }
    return film, names


def touch(path: Path, content: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def link(path: Path, target: Path) -> None:
    """Link to a folder or a file. Windows lets everybody link folders, but the link to a file can skip the test."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32" and target.is_dir():
        import _winapi

        _winapi.CreateJunction(str(target.resolve()), str(path))
        return
    try:
        path.symlink_to(target.resolve(), target_is_directory=target.is_dir())
    except OSError as error:
        raise unittest.SkipTest(f"this computer does not allow links to files: {error}") from None


def character_table(characters: str) -> bytes:
    """Build a font subtable in format 4 that gives the characters the glyphs 1, 2, 3 and so on."""
    codes = sorted(map(ord, characters))
    shifts = [(glyph - code) & 0xFFFF for glyph, code in enumerate(codes, start=1)]
    ends, count = [*codes, 0xFFFF], len(codes) + 1
    values = [4, 16 + count * 8, 0, count * 2, 0, 0, 0, *ends, 0, *ends, *shifts, 1, *([0] * count)]
    return struct.pack(f">{len(values)}H", *values)


def tiny_font(tables: str | Mapping[tuple[int, int], bytes], widths: Sequence[int] = ()) -> bytes:
    """Build a font that only says which characters it has, from the characters or from finished subtables.

    With ``widths`` it also says how wide glyph 0 and the next ones are, in thousandths of the font size.
    """
    if isinstance(tables, str):
        tables = {(3, 1): character_table(tables)}
    records, content = b"", b""
    for (platform, encoding), table in tables.items():
        records += struct.pack(">HHL", platform, encoding, 4 + len(tables) * 8 + len(content))
        content += table
    cmap = struct.pack(">HH", 0, len(tables)) + records + content
    parts = {b"cmap": cmap}
    if widths:
        parts |= {b"head": bytes(18) + struct.pack(">H", 1000), b"hhea": bytes(34) + struct.pack(">H", len(widths))}
        parts[b"hmtx"] = b"".join(struct.pack(">HH", width, 0) for width in widths)
    return _font_file(parts)


def pictures(stream: bytes, channels: int = 1) -> list[list[bytes]]:
    """Return the pixel rows of every PNG picture in a file, with one byte for each channel."""
    found: list[list[bytes]] = []
    for picture in stream.split(b"\x89PNG\r\n\x1a\n")[1:]:
        width, height = struct.unpack(">II", picture[8:16])
        start, line = picture.index(b"IDAT"), width * channels + 1
        length = struct.unpack(">I", picture[start - 4 : start])[0]
        pixels = zlib.decompress(picture[start + 4 : start + 4 + length])
        found.append([pixels[row * line + 1 : (row + 1) * line] for row in range(height)])
    return found


def _font_file(parts: Mapping[bytes, bytes]) -> bytes:
    head, content = struct.pack(">4s4H", b"\0\1\0\0", len(parts), 0, 0, 0), b""
    for tag, part in parts.items():
        head += struct.pack(">4s3L", tag, 0, 12 + len(parts) * 16 + len(content), len(part))
        content += part
    return head + content


def load_script(name: str) -> ModuleType:
    """Import a file from scripts/, which is not part of the package."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
