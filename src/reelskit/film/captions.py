from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from reelskit.delivery.profiles import Platform
from reelskit.film.font import Font, readable_font
from reelskit.film.layout import TextBlock, line_widths
from reelskit.film.spec import Captions, FilmSpec, Scene
from reelskit.project import captions
from reelskit.project.margins import Element, covered, violations
from reelskit.project.speakers import Speaker
from reelskit.schema import SpecError
from reelskit.standards import DEFAULT_LINE_HEIGHT, LAYOUT_SIZE, MAX_TEXT_SIZE, MIN_TEXT_SIZE

BASELINE = 0.95
BOX_PADDING_X = 0.35
BOX_PADDING_Y = 0.15
SOUND_SIZE = 0.8
NAME_LENGTH = 30


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptionScene(Scene):
    """Caption on its way to ffmpeg. As a scene it gets its files, its frames and its scale like any other text."""

    box_color: str | None = None


def _lines(caption: captions.Caption) -> list[str]:
    return [line.strip() for line in caption.text.splitlines() if line.strip()]


def _speaker(file: captions.CaptionFile, caption: captions.Caption) -> Speaker | None:
    return file.speakers[caption.speaker] if caption.speaker else None


def _align(speaker: Speaker | None) -> str:
    return speaker.side if speaker and speaker.side else "center"


def _look(style: Captions, caption: captions.Caption) -> Captions:
    """Return the style of one caption. A sound is smaller than speech, so that nobody takes it for spoken words."""
    if caption.kind != captions.SOUND:
        return style
    return replace(style, size=max(MIN_TEXT_SIZE, round(style.size * SOUND_SIZE)))


def _scene(style: Captions, file: captions.CaptionFile, caption: captions.Caption) -> CaptionScene:
    speaker = _speaker(file, caption)
    return CaptionScene(
        start=caption.start,
        end=caption.end,
        text="\n".join(_lines(caption)),
        size=_look(style, caption).size,
        color=speaker.color if speaker and speaker.color else style.color,
        y=style.y,
        align=_align(speaker),
        font=style.font,
        box_color=style.box_color,
    )


def with_captions(spec: FilmSpec, root: Path) -> FilmSpec:
    """Add the captions as the last scenes, which paints them above everything else."""
    style = spec.captions
    if style is None:
        return spec
    file = captions.load_shown(root / style.file)
    shown = tuple(_scene(style, file, caption) for caption in file.captions)
    return replace(spec, scenes=spec.scenes + shown, captions=None)


def _left(caption: CaptionScene, frame_width: int) -> str:
    """Return the left edge of the letters. A box at a side of the frame needs room between its edge and them."""
    edge, padding = caption.drawn_left(frame_width), round(caption.size * BOX_PADDING_X)
    if caption.box_color is None or caption.align == "center":
        return edge
    return f"{edge}{'+' if caption.align == 'left' else '-'}{padding}"


def caption_layers(caption: CaptionScene, font: str, files: list[str], enable: str, frame_width: int) -> list[str]:
    """Draw every box before the first text, because the box of a line reaches into the letters of its neighbours.

    Lines stand on a baseline. Without it ffmpeg moves each line up or down with the height of its letters.
    """
    size, left = caption.size, _left(caption, frame_width)
    texts = [
        (f"drawtext=fontfile={font}:textfile={file}:expansion=none:fontsize={size}:x={left}", top)
        for file, top in zip(files, caption.line_tops, strict=True)
    ]
    boxes: list[str] = []
    if color := caption.box_color:
        padding = f"{round(size * BOX_PADDING_Y)}|{round(size * BOX_PADDING_X)}"
        box = f"fontcolor={color}:box=1:boxcolor={color}:boxborderw={padding}:boxh={round(size * DEFAULT_LINE_HEIGHT)}"
        boxes = [f"{text}:y={top}:y_align=font:{box}:enable={enable}" for text, top in texts]
    letters = f"y_align=baseline:fontcolor={caption.color}:enable={enable}"
    return boxes + [f"{text}:y={top + round(size * BASELINE)}:{letters}" for text, top in texts]


def _name(number: int, caption: captions.Caption) -> str:
    words = " ".join(caption.text.split())
    return f"caption {number} '{words if len(words) <= NAME_LENGTH else words[:NAME_LENGTH].rstrip() + '...'}'"


def _padding(style: Captions, ratio: float) -> int:
    return round(style.size * ratio) if style.box_color else 0


def _elements(style: Captions, file: captions.CaptionFile, font: Font | None) -> list[Element]:
    """Return the place of each caption that has text, with its box."""
    elements: list[Element] = []
    for number, caption in enumerate(file.captions, start=1):
        if lines := _lines(caption):
            look, align = _look(style, caption), _align(_speaker(file, caption))
            side, above = _padding(look, BOX_PADDING_X), _padding(look, BOX_PADDING_Y)
            block = TextBlock(text="\n".join(lines), size=look.size, y=style.y, align=align)
            width = max(line_widths(block, font)) + 2 * side
            place = block.left(width), width, block.top - above, block.height + 2 * above
            elements.append(Element(_name(number, caption), *place))
    return elements


def _frame_problems(style: Captions, elements: list[Element]) -> list[str]:
    """Check only the caption with the most lines, because every caption starts at the same ``y``."""
    if not elements:
        return []
    tallest = max(elements, key=lambda element: element.height or 0)
    height, above = round(tallest.height or 0), _padding(style, BOX_PADDING_Y)
    lowest = LAYOUT_SIZE[1] - height + above
    if lowest < above:
        return [f"{tallest.name} is {height} px high, more than the frame, use fewer lines or a smaller size"]
    if not above <= style.y <= lowest:
        return [f"captions: y is {style.y}, it must be from {above} to {lowest} px to keep {tallest.name} in the frame"]
    return []


def _layout_problems(style: Captions, file: captions.CaptionFile, font: Font | None) -> list[str]:
    if not MIN_TEXT_SIZE <= style.size <= MAX_TEXT_SIZE:
        return [f"captions: size is {style.size}, it must be from {MIN_TEXT_SIZE} to {MAX_TEXT_SIZE} px"]
    elements = _elements(style, file, font)
    edges = [edge for element in elements for edge in violations([element])[:1]]
    advice = "put a line break in its text or use a smaller size"
    return _frame_problems(style, elements) + [f"{edge}, {advice}" for edge in edges]


def _load(file: str, root: Path) -> tuple[captions.CaptionFile, list[str]]:
    path = root / file
    if path.suffix.lower() != ".json" or not path.is_file():
        advice = "give the path to a captions.json, `reels captions` makes it from an SRT, WebVTT or ASS file"
        return captions.CaptionFile(()), [f"missing captions file: {file} ({advice})"]
    try:
        found = captions.load_shown(path)
    except SpecError as error:
        return captions.CaptionFile(()), error.problems
    return found, [] if found.captions else [f"{path.name}: the file has no captions"]


def caption_blocks(spec: FilmSpec, root: Path) -> dict[str, CaptionScene]:
    """Return the captions that a film can show, by the name that messages use."""
    if spec.captions is None or spec.composition is not None:
        return {}
    file, _ = _load(spec.captions.file, root)
    return {
        _name(number, caption): _scene(spec.captions, file, caption)
        for number, caption in enumerate(file.captions, start=1)
        if _lines(caption) and 0 <= caption.start < caption.end
    }


def caption_problems(spec: FilmSpec, root: Path) -> list[str]:
    """Return every rule that the captions of a text film break, in their file and in their style.

    A font that cannot be read already has its own message.
    """
    style = spec.captions
    if style is None:
        return []
    name = style.font or spec.font
    font = readable_font(root / name)
    file, problems = _load(style.file, root)
    items = list(file.captions)
    found = captions.text_problems(items) + captions.timing_problems(items, spec.duration_s)
    problems += [f"{Path(style.file).name}: {problem}" for problem in found]
    if font is not None:
        problems += [f"captions: {problem}" for problem in captions.font_problems(items, root, [name])]
    return problems + _layout_problems(style, file, font)


def covered_captions(spec: FilmSpec, root: Path, platform: Platform) -> list[str]:
    """List captions under the interface of a platform. Those with the same number of lines share one message."""
    if spec.captions is None or spec.composition is not None:
        return []
    file, _ = _load(spec.captions.file, root)
    rows: dict[float | None, list[Element]] = {}
    for element in _elements(spec.captions, file, None):
        rows.setdefault(element.height, []).append(element)
    named = [
        replace(first, name=f"{first.name} and {len(others)} more") if others else first
        for first, *others in rows.values()
    ]
    return [f"{problem}, change y or size of the captions" for problem in covered(named, platform)]
