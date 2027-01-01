"""Turns a Figma frame, or a frame that was saved as SVG by hand, into an animated film with one element per layer."""

from __future__ import annotations

import json
import re
import shutil
import xml.etree.ElementTree as ET
from base64 import b64encode
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from dataclasses import replace as changed
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import PLATFORMS, VERTICAL
from reelskit.project import assets
from reelskit.project.scaffold import slug_from, write_json
from reelskit.project.workspace import ASSETS
from reelskit.standards import LAYOUT_SIZE

SVG = "http://www.w3.org/2000/svg"
LAYERS_FOLDER = Path("brand") / "figma"
FONT_TYPES = frozenset({".otf", ".ttf", ".woff", ".woff2"})
DURATION_S = 8.0
_WEIGHTS = {
    100: ("thin",),
    200: ("extralight",),
    300: ("light",),
    400: ("", "regular", "book"),
    500: ("medium",),
    600: ("semibold",),
    700: ("bold",),
    800: ("extrabold",),
    900: ("black", "heavy"),
}
_VARIABLE_WORDS = frozenset(
    {"variable", "variablefontwght", "variablefontopszwght", "variablefontwdthwght", "wght", "vf"}
)
_ITALIC_VARIABLE_WORDS = frozenset(
    {joined for word in _VARIABLE_WORDS for joined in (f"italic{word}", f"{word}italic")}
)
_DECORATIONS = {"UNDERLINE": "underline", "STRIKETHROUGH": "line-through"}
_VERTICAL = {"CENTER": "center", "BOTTOM": "flex-end"}


@dataclass(frozen=True, slots=True)
class Layer:
    """One layer of the frame, in pixels of the frame. A ``text`` layer has a style, the others have a file."""

    name: str
    kind: str
    x: float
    y: float
    width: float
    height: float
    file: str = ""
    text: str = ""
    style: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Frame:
    name: str
    width: float
    height: float
    background: str
    layers: tuple[Layer, ...]


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_font(root: Path, family: str, weight: int, italic: bool = False) -> Path | None:
    """Return the font file in ``work/assets/fonts`` for this family, weight and slant, or None."""
    folder = root / ASSETS / "fonts"
    wanted = _plain(family)
    if not wanted or not folder.is_dir():
        return None
    files = sorted(path for path in folder.rglob("*") if path.suffix.lower() in FONT_TYPES)
    rest = {path: _plain(path.stem)[len(wanted) :] for path in files if _plain(path.stem).startswith(wanted)}
    static = _WEIGHTS.get(weight, ())
    variable = _VARIABLE_WORDS
    if italic:
        static = tuple(f"{word}italic" for word in static)
        variable = _ITALIC_VARIABLE_WORDS
    for words in (static, variable):
        if found := next((path for path, word in rest.items() if word in words), None):
            return found
    return None


def fit(width: float, height: float) -> tuple[float, float, float]:
    """Return the scale and the offset that put a frame in the middle of the vertical layout."""
    scale = min(LAYOUT_SIZE[0] / width, LAYOUT_SIZE[1] / height)
    return scale, (LAYOUT_SIZE[0] - width * scale) / 2, (LAYOUT_SIZE[1] - height * scale) / 2


def size_warnings(width: float, height: float) -> list[str]:
    if (round(width), round(height)) == LAYOUT_SIZE:
        return []
    return [f"the frame is {width:g} x {height:g} and not 1080 x 1920, so it is scaled to fit"]


def unsafe(frame: Frame, name: str, box: tuple[float, float, float, float]) -> str | None:
    """Warn when a box of text, given in pixels of the frame, leaves the safe area of the platforms."""
    scale, left, top = fit(frame.width, frame.height)
    zones = PLATFORMS["all"].zones_for(VERTICAL)
    x, y, width, height = box[0] * scale + left, box[1] * scale + top, box[2] * scale, box[3] * scale
    sides = [
        side
        for side, out in (
            ("top", y < zones.top),
            ("bottom", y + height > LAYOUT_SIZE[1] - zones.bottom),
            ("left", x < zones.left),
            ("right", x + width > LAYOUT_SIZE[0] - zones.right),
        )
        if out
    ]
    return f"text of layer '{name}' leaves the safe area at the {', '.join(sides)}" if sides else None


def _hex(paint: Mapping[str, Any], opacity: float = 1.0) -> str:
    color = paint.get("color", {})
    levels = [round(float(color.get(channel, 0)) * 255) for channel in "rgb"]
    alpha = float(color.get("a", 1)) * float(paint.get("opacity", 1)) * opacity
    tail = "" if alpha >= 1 else f"{round(alpha * 255):02X}"
    return "#" + "".join(f"{level:02X}" for level in levels) + tail


def _paints(node: Mapping[str, Any], key: str = "fills") -> list[Mapping[str, Any]]:
    return [paint for paint in node.get(key, []) if paint.get("visible", True)]


def _walk(node: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    yield node
    for child in node.get("children", []):
        yield from _walk(child)


def find_frame(document: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    """Return the frame with this name. Frames on a page come before frames inside other layers."""
    pages = document.get("children", [])
    top = [child for page in pages for child in page.get("children", [])]
    for nodes in (top, list(_walk(document))):
        found = [node for node in nodes if node.get("name") == name and node.get("type") in ("FRAME", "COMPONENT")]
        if len(found) > 1:
            raise ValueError(f"{len(found)} frames are named '{name}', give each one its own name")
        if found:
            return found[0]
    names = ", ".join(str(node.get("name")) for node in top if node.get("type") in ("FRAME", "COMPONENT"))
    raise ValueError(f"no frame is named '{name}', the file has: {names or 'no frames'}")


def _box(node: Mapping[str, Any], origin: Mapping[str, float]) -> tuple[float, float, float, float]:
    box = node.get("absoluteRenderBounds") or node["absoluteBoundingBox"]
    return (box["x"] - origin["x"], box["y"] - origin["y"], box["width"], box["height"])


def _is_plain_group(node: Mapping[str, Any]) -> bool:
    """A group that draws nothing itself can be split, so that the text inside stays text."""
    painted = _paints(node) or _paints(node, "strokes") or _paints(node, "effects")
    masked = any(child.get("isMask") for child in node.get("children", []))
    return (
        node.get("type") in ("GROUP", "FRAME")
        and not painted
        and not masked
        and not node.get("clipsContent")
        and node.get("opacity", 1) == 1
        and any(child.get("type") == "TEXT" for child in _walk(node))
    )


def _layer_nodes(nodes: Sequence[Mapping[str, Any]]) -> Iterator[Mapping[str, Any]]:
    for node in nodes:
        if not node.get("visible", True) or not node.get("absoluteBoundingBox"):
            continue
        if _is_plain_group(node):
            yield from _layer_nodes(node["children"])
        else:
            yield node


def _keeps_text(node: Mapping[str, Any], root: Path) -> Path | None:
    style = node.get("style", {})
    paints = _paints(node)
    simple = not node.get("characterStyleOverrides") and len(paints) == 1 and paints[0].get("type") == "SOLID"
    plain = style.get("textCase", "ORIGINAL") == "ORIGINAL" and not _paints(node, "effects")
    if not (simple and plain) or _paints(node, "strokes") or node.get("rotation"):
        return None
    weight = int(style.get("fontWeight", 400))
    return find_font(root, str(style.get("fontFamily", "")), weight, bool(style.get("italic")))


def _text_style(node: Mapping[str, Any], font: str) -> dict[str, str]:
    style = node["style"]
    values = {
        "fontFamily": font,
        "fontWeight": str(int(style.get("fontWeight", 400))),
        "fontSize": f"{style['fontSize']:g}px",
        "color": _hex(_paints(node)[0], float(node.get("opacity", 1))),
        "textAlign": str(style.get("textAlignHorizontal", "LEFT")).lower().replace("justified", "justify"),
        "letterSpacing": f"{style.get('letterSpacing', 0):g}px",
    }
    if height := style.get("lineHeightPx"):
        values["lineHeight"] = f"{height:g}px"
    if decoration := _DECORATIONS.get(str(style.get("textDecoration"))):
        values["textDecoration"] = decoration
    if place := _VERTICAL.get(str(style.get("textAlignVertical"))):
        box = node["absoluteBoundingBox"]
        values |= {"height": f"{box['height']:g}px", "display": "flex", "flexDirection": "column"}
        values["justifyContent"] = place
    return values


@dataclass(frozen=True, slots=True)
class Imported:
    frame: Frame
    files: Mapping[str, bytes]
    fonts: Mapping[str, Path]
    warnings: tuple[str, ...]


def _file_name(number: int, name: str, suffix: str) -> str:
    return f"{number:02d}-{slug_from(name) or 'layer'}.{suffix}"


def from_figma(node: Mapping[str, Any], root: Path, renders: Any) -> Imported:
    """Read a frame node. ``renders(ids, kind)`` returns the pictures of nodes."""
    origin = node["absoluteBoundingBox"]
    background = ""
    warnings = size_warnings(origin["width"], origin["height"])
    fills = _paints(node)
    if len(fills) == 1 and fills[0].get("type") == "SOLID":
        background = _hex(fills[0])
    elif fills:
        warnings.append("the background of the frame is not a single color and was left out")
    nodes = list(_layer_nodes(node.get("children", [])))
    if any(child.get("isMask") for child in _walk(node)):
        warnings.append("masks between separate layers are not applied")
    fonts: dict[str, Path] = {}
    texts: dict[str, str] = {}
    pictures: dict[str, list[str]] = {"svg": [], "png": []}
    for child in nodes:
        if child.get("type") == "TEXT":
            if font := _keeps_text(child, root):
                texts[child["id"]] = font.name
                fonts[font.name] = font
                continue
            warnings.append(
                f"text of layer '{child['name']}' was saved as a picture, because it has a mixed or special style "
                "or its font is not in work/assets/fonts"
            )
        elif any(inner.get("type") == "TEXT" for inner in _walk(child)):
            warnings.append(f"text inside layer '{child['name']}' was saved as part of its picture")
        image = not child.get("children") and [paint.get("type") for paint in _paints(child)] == ["IMAGE"]
        pictures["png" if image else "svg"].append(child["id"])
    drawn = {kind: renders(ids, kind) for kind, ids in pictures.items()}
    files: dict[str, bytes] = {}
    layers: list[Layer] = []
    for number, child in enumerate(nodes, 1):
        name, key = str(child.get("name", "layer")), child["id"]
        if key in texts:
            box = _box({"absoluteBoundingBox": child["absoluteBoundingBox"]}, origin)
            style = _text_style(child, texts[key])
            layers.append(Layer(name, "text", *box, text=str(child.get("characters", "")), style=style))
            continue
        kind = "png" if key in drawn["png"] else "svg"
        file = _file_name(number, name, kind)
        files[file] = drawn[kind][key]
        layers.append(Layer(name, kind, *_box(child, origin), file=file))
    frame = Frame(str(node["name"]), origin["width"], origin["height"], background, tuple(layers))
    for child in _walk(node):
        shown = child.get("type") == "TEXT" and child.get("visible", True) and child.get("absoluteBoundingBox")
        if shown and (warning := unsafe(frame, str(child.get("name")), _box(child, origin))):
            warnings.append(warning)
    return Imported(frame, files, fonts, tuple(warnings))


def _number(text: str | None) -> float | None:
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)(?:px)?\s*", text or "")
    return float(match[1]) if match else None


def _tag(element: ET.Element) -> str:
    return element.tag.rpartition("}")[2]


def _font_rule(family: str, font: Path, weight: int, slant: str) -> ET.Element:
    style = ET.Element(f"{{{SVG}}}style")
    data = b64encode(font.read_bytes()).decode()
    name = family.replace("\\", "").replace('"', "")
    source = f"url(data:font/{font.suffix[1:]};base64,{data})"
    style.text = f'@font-face {{ font-family: "{name}"; font-weight: {weight}; font-style: {slant}; src: {source} }}'
    return style


def _svg_text(frame: Frame, layer: ET.Element, name: str, root: Path) -> tuple[list[ET.Element], list[str]]:
    """Return the font rules that the text of one layer needs, and what to warn about."""
    rules: dict[tuple[str, int, str], ET.Element] = {}
    warnings: list[str] = []
    for text in (element for element in layer.iter() if _tag(element) == "text"):
        family = text.get("font-family", "").split(",")[0].strip().strip("'\"")
        raw = text.get("font-weight", "400")
        weight = {"normal": 400, "bold": 700}.get(raw, int(raw) if raw.isdigit() else 400)
        slant = "italic" if text.get("font-style") in ("italic", "oblique") else "normal"
        font = find_font(root, family, weight, slant == "italic")
        if not font and slant == "italic" and (upright := find_font(root, family, weight)):
            rules[(family, weight, "normal")] = _font_rule(family, upright, weight, "normal")
            warnings.append(
                f"the italic font of {family} is not in work/assets/fonts, so the browser slants the upright one "
                f"in layer '{name}'"
            )
        elif font:
            rules[(family, weight, slant)] = _font_rule(family, font, weight, slant)
        else:
            warnings.append(
                f"the font {family or 'of a text'} is not in work/assets/fonts, so layer '{name}' can look different, "
                "or export the SVG again with 'Outline text' on"
            )
        size = _number(text.get("font-size")) or 0
        for point in [text, *text]:
            x, y = _number(point.get("x")), _number(point.get("y"))
            if x is not None and y is not None and (warning := unsafe(frame, name, (x, y - size, 0, size))):
                warnings.append(warning)
    return list(rules.values()), list(dict.fromkeys(warnings))


def from_svg(path: Path, root: Path, name: str = "") -> Imported:
    """Split a frame that was exported by hand. Every layer keeps the size of the frame, so it stays in place."""
    ET.register_namespace("", SVG)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    try:
        document = ET.parse(path).getroot()
    except ET.ParseError as error:
        raise ValueError(f"{path.name} is not a readable SVG file: {error}") from None
    box = [float(value) for value in document.get("viewBox", "").replace(",", " ").split()]
    width = box[2] if len(box) == 4 else _number(document.get("width"))
    height = box[3] if len(box) == 4 else _number(document.get("height"))
    if _tag(document) != "svg" or not width or not height:
        raise ValueError(f"{path.name} is not an SVG file with a size")
    shared = [child for child in document if _tag(child) in ("defs", "style")]
    drawn = [child for child in document if child not in shared]
    wrappers: list[ET.Element] = []
    while len(drawn) == 1 and _tag(drawn[0]) == "g" and len(drawn[0]):
        wrappers.append(drawn[0])
        drawn = [child for child in drawn[0] if _tag(child) not in ("defs", "style")]
        shared += [child for child in wrappers[-1] if _tag(child) in ("defs", "style")]
    frame = Frame(name or path.stem, width, height, "", ())
    warnings = size_warnings(width, height)
    files: dict[str, bytes] = {}
    layers: list[Layer] = []
    for number, child in enumerate(drawn, 1):
        title = child.get("id") or f"{_tag(child)} {number}"
        rules, found = _svg_text(frame, child, title, root)
        warnings += found
        copy = ET.Element(document.tag, document.attrib)
        copy.extend([*shared, *rules])
        parent = copy
        for wrapper in wrappers:
            parent = ET.SubElement(parent, wrapper.tag, wrapper.attrib)
        parent.append(child)
        file = _file_name(number, title, "svg")
        files[file] = ET.tostring(copy, encoding="utf-8")
        layers.append(Layer(title, "svg", 0, 0, width, height, file=file))
    if not layers:
        raise ValueError(f"{path.name} has no layers")
    return Imported(Frame(frame.name, width, height, "", tuple(layers)), files, {}, tuple(warnings))


_PAGE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Imported frame</title>
    <style>html, body { margin: 0 } #stage, #frame { position: absolute; overflow: hidden }
      #stage { inset: 0; background: #000 } .layer { position: absolute; margin: 0; white-space: pre-wrap }</style>
    <script type="importmap">
      { "imports": { "motion": "/@reelskit/motion.js" } }
    </script>
  </head>
  <body>
    <main id="stage"><div id="frame"></div></main>
    <script type="module" src="NAME.js"></script>
  </body>
</html>
"""

_SCRIPT = """import { createFilm, ease, tween } from 'motion';
import scene from '../data/NAME.json' with { type: 'json' };

const frame = document.getElementById('frame');
Object.assign(frame.style, {
  width: `${scene.width}px`,
  height: `${scene.height}px`,
  left: `${(1080 - scene.width) / 2}px`,
  top: `${(1920 - scene.height) / 2}px`,
  scale: Math.min(1080 / scene.width, 1920 / scene.height),
  background: scene.background,
});

const fonts = [];
const pictures = [];
const nodes = scene.layers.map((layer) => {
  const node = document.createElement(layer.kind === 'text' ? 'p' : 'img');
  node.className = 'layer';
  node.dataset.layer = layer.name;
  Object.assign(node.style, { left: `${layer.x}px`, top: `${layer.y}px`, width: `${layer.width}px` });
  if (layer.kind === 'text') {
    node.textContent = layer.text;
    Object.assign(node.style, layer.style, { fontFamily: `"${layer.style.fontFamily}"` });
    const family = layer.style.fontFamily;
    const source = `url("NAME/fonts/${encodeURIComponent(family)}")`;
    const face = new FontFace(family, source, { weight: layer.style.fontWeight });
    document.fonts.add(face);
    fonts.push(face.load());
  } else {
    node.style.height = `${layer.height}px`;
    node.src = `NAME/${layer.file}`;
    pictures.push(node.decode());
  }
  frame.append(node);
  return node;
});

const duration = DURATION;
const step = Math.min(0.15, (duration * 0.4) / nodes.length);
createFilm({
  duration,
  scenes: [
    {
      root: frame,
      from: 0,
      to: duration,
      update: (t) =>
        nodes.forEach((node, index) => {
          const shown = tween(t, index * step, 0.6, ease.expoOut);
          node.style.opacity = shown;
          node.style.translate = `0 ${40 * (1 - shown)}px`;
        }),
    },
  ],
  ready: Promise.all([...fonts, ...pictures]),
});
"""


def save(imported: Imported, root: Path, project: Path, source: str, replace: bool) -> list[Path]:
    """Write the layers to the assets and to the project, the page, the scene file and the manifest entries."""
    if not project.resolve().is_relative_to(root.resolve()):
        raise ValueError("the project must be inside the folder where you run reels, such as work/projects/<name>")
    name = f"figma-{slug_from(imported.frame.name) or 'frame'}"
    page, script = project / "film" / f"{name}.html", project / "film" / f"{name}.js"
    scene = project / "data" / f"{name}.json"
    stored = root / ASSETS / LAYERS_FOLDER / f"{project.resolve().name}-{name}"
    if not replace and (taken := [path for path in (page, script, scene, stored) if path.exists()]):
        raise FileExistsError(f"{taken[0]} exists, add --replace to import the frame again")
    motion = project / "data" / "motion.json"
    duration = DURATION_S
    if motion.is_file():
        duration = float(json.loads(motion.read_text(encoding="utf-8-sig")).get("duration", DURATION_S))
    copies = project / "film" / name
    saved: list[Path] = []
    for folder in (stored, copies):
        folder.mkdir(parents=True, exist_ok=True)
    for file, data in imported.files.items():
        (stored / file).write_bytes(data)
        (copies / file).write_bytes(data)
        saved.append(stored / file)
    for file, font in imported.fonts.items():
        (copies / "fonts").mkdir(exist_ok=True)
        shutil.copyfile(font, copies / "fonts" / file)
    scene.parent.mkdir(parents=True, exist_ok=True)
    write_json(scene, asdict(imported.frame))
    page.write_text(_PAGE.replace("NAME", name), encoding="utf-8")
    script.write_text(_SCRIPT.replace("NAME", name).replace("DURATION;", f"{duration:g};"), encoding="utf-8")
    if not motion.exists():
        write_json(
            motion,
            {"page": page.resolve().relative_to(root.resolve()).as_posix(), "duration": duration, "shutter": 0.5},
        )
    _note(root / ASSETS, saved, source)
    return [scene, page, script]


def _note(folder: Path, files: list[Path], source: str) -> None:
    paths = {file.relative_to(folder).as_posix() for file in files}
    assets.note_files(folder, "brand", files)
    records = [
        changed(record, source=source, sha256=assets.sha256_file(folder / record.path))
        if record.path in paths
        else record
        for record in assets.load_manifest(folder)
    ]
    assets.save_manifest(folder, records)


def _token_name(name: str) -> str:
    return re.sub(r"[.{}$]+|/+|\s+", "-", name).strip("-") or "style"


def theme_tokens(data: Mapping[str, Any]) -> dict[str, Any]:
    """Return the color and text styles of a Figma file as design tokens, or an empty object."""
    styles = data.get("styles", {})
    groups: dict[str, dict[str, Any]] = {"color": {}, "font": {}, "size": {}}
    for node in _walk(data.get("document", {})):
        used = node.get("styles", {})
        for role, key in used.items():
            style = styles.get(key)
            if not style:
                continue
            name = _token_name(str(style.get("name", key)))
            paints = _paints(node, "strokes" if role.startswith("stroke") else "fills")
            if style.get("styleType") == "FILL" and len(paints) == 1 and paints[0].get("type") == "SOLID":
                groups["color"].setdefault(name, {"$value": _hex(paints[0])})
            elif style.get("styleType") == "TEXT" and node.get("style", {}).get("fontFamily"):
                font = node["style"]
                groups["font"].setdefault(name, {"$value": font["fontFamily"]})
                groups["size"].setdefault(name, {"$value": {"value": font["fontSize"], "unit": "px"}})
    types = {"color": "color", "font": "fontFamily", "size": "dimension"}
    return {group: {"$type": types[group], **values} for group, values in groups.items() if values}
