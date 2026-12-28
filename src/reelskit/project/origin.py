"""How an AI tool made an asset: the optional manifest fields, and what a PNG file says about them."""

from __future__ import annotations

import json
import struct
import zlib
from collections.abc import Iterator, Mapping
from contextlib import suppress
from pathlib import Path

FIELDS = ("tool", "model", "prompt", "seed", "created", "terms")
AI_FIELDS = ("tool", "model", "prompt", "seed")
PRIVATE_FIELDS = ("prompt",)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT_CHUNKS = (b"tEXt", b"zTXt", b"iTXt")
LONGEST_CHUNK = 1_000_000
LONGEST_VALUE = 4000


def made_by_ai(extra: Mapping[str, object]) -> str:
    """Return the tool and model of an AI-made asset, or "" for any other. The prompt is never part of it."""
    if not any(extra.get(name) not in (None, "") for name in AI_FIELDS):
        return ""
    named = [" ".join(str(extra[name]).split()) for name in ("tool", "model") if extra.get(name)]
    return ", ".join(named) or "tool not noted"


def _inflate(data: bytes) -> bytes:
    return zlib.decompressobj().decompress(data, LONGEST_CHUNK)


def _text(kind: bytes, data: bytes) -> tuple[str, str]:
    key, _, rest = data.partition(b"\0")
    if kind == b"tEXt":
        value = rest.decode("latin-1")
    elif kind == b"zTXt":
        value = _inflate(rest[1:]).decode("latin-1")
    else:
        compressed, rest = rest[:1] == b"\x01", rest[2:]
        _, _, rest = rest.partition(b"\0")
        _, _, rest = rest.partition(b"\0")
        value = (_inflate(rest) if compressed else rest).decode("utf-8", errors="replace")
    return key.decode("latin-1"), value


def _chunks(content: bytes) -> Iterator[tuple[bytes, bytes]]:
    """Yield the type of every whole chunk of a PNG file and all of its bytes, with length and checksum."""
    position = len(PNG_SIGNATURE)
    while position + 12 <= len(content):
        (length,) = struct.unpack_from(">I", content, position)
        end = position + 12 + length
        if end > len(content):
            return
        yield content[position + 4 : position + 8], content[position:end]
        position = end


def png_texts(path: Path) -> dict[str, str]:
    content = path.read_bytes()
    if not content.startswith(PNG_SIGNATURE):
        return {}
    texts: dict[str, str] = {}
    for kind, chunk in _chunks(content):
        if kind in TEXT_CHUNKS and len(chunk) <= LONGEST_CHUNK:
            with suppress(zlib.error):
                key, value = _text(kind, chunk[8:-4])
                texts[key] = value
    return texts


def _web_ui(parameters: str) -> dict[str, str]:
    """Read the ``parameters`` text of Stable Diffusion web interfaces: the prompt, then a line of settings."""
    lines = parameters.strip().splitlines()
    if not lines or not lines[-1].startswith("Steps: "):
        return {}
    settings = dict(part.split(": ", 1) for part in lines[-1].split(", ") if ": " in part)
    prompt = "\n".join(lines[:-1]).partition("Negative prompt:")[0].strip()
    found = {"tool": "Stable Diffusion web UI", "prompt": prompt}
    return found | {"model": settings.get("Model", ""), "seed": settings.get("Seed", "")}


def _comfy(graph: Mapping[str, object]) -> dict[str, str]:
    """Read the node graph of ComfyUI. The prompt is the text node that feeds ``positive`` of a sampler."""
    nodes = {key: node["inputs"] for key, node in graph.items() if isinstance(node, dict) and "inputs" in node}
    found: dict[str, str] = {}
    for inputs in nodes.values():
        if not isinstance(inputs, dict):
            continue
        for name, field in (("ckpt_name", "model"), ("unet_name", "model"), ("seed", "seed"), ("noise_seed", "seed")):
            if isinstance(inputs.get(name), (str, int)):
                found.setdefault(field, str(inputs[name]))
        link = inputs.get("positive")
        if isinstance(link, list) and link:
            source = nodes.get(str(link[0]))
            if isinstance(source, dict) and isinstance(source.get("text"), str):
                found.setdefault("prompt", source["text"])
    return {"tool": "ComfyUI"} | found if found else {}


def read_file(path: Path) -> dict[str, str]:
    """Return what a PNG file says about its making. Other files, and Content Credentials, are not read."""
    if path.suffix.lower() != ".png":
        return {}
    texts = png_texts(path)
    found = _web_ui(texts.get("parameters", ""))
    if not found and texts.get("prompt", "").lstrip().startswith("{"):
        with suppress(ValueError, RecursionError):
            found = _comfy(json.loads(texts["prompt"]))
    elif not found:
        found = {name: texts[name] for name in FIELDS if name in texts}
    return {name: found[name][:LONGEST_VALUE] for name in FIELDS if found.get(name)}


def without_texts(content: bytes) -> bytes:
    """Return a PNG file without its text and EXIF chunks, so that a copy for another person carries no prompt
    and no place where a picture was taken.
    """
    return PNG_SIGNATURE + b"".join(chunk for kind, chunk in _chunks(content) if kind not in (*TEXT_CHUNKS, b"eXIf"))
