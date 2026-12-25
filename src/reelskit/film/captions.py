from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path

from reelskit.delivery.profiles import Platform
from reelskit.film.font import FontError, load_font
from reelskit.film.spec import CHAR_WIDTH_RATIO, Captions, FilmSpec, Scene
from reelskit.project import captions
from reelskit.project.margins import Element, covered, violations
from reelskit.schema import SpecError
from reelskit.standards import LAYOUT_SIZE, MAX_TEXT_SIZE, MIN_TEXT_SIZE

LINE_HEIGHT = 1.2
BASELINE = 0.95
BOX_PADDING_X = 0.35
BOX_PADDING_Y = 0.15
NAME_LENGTH = 30


@dataclass(frozen=True, slots=True)
class CaptionScene(Scene):
    """Caption on its way to ffmpeg. As a scene it gets its files, its frames and its scale like any other text."""

    box_color: str | None = None


def _lines(caption: captions.Caption) -> list[str]:
    return [line.strip() for line in caption.text.splitlines() if line.strip()]


def with_captions(spec: FilmSpec, root: Path) -> FilmSpec:
    """Add the captions as the last scenes, which paints them above everything else."""
    style = spec.captions
    if style is None:
        return spec
    shown = tuple(
        CaptionScene(
            start=caption.start,
            end=caption.end,
            text="\n".join(_lines(caption)),
            size=style.size,
            color=style.color,
            y=style.y,
            font=style.font,
            box_color=style.box_color,
        )
        for caption in captions.load(root / style.file)
    )
    return replace(spec, scenes=spec.scenes + shown, captions=None)


def caption_layers(caption: CaptionScene, font: str, files: list[str], enable: str) -> list[str]:
    """Draw every box before the first text, because the box of a line reaches into the letters of its neighbours.

    Lines stand on a baseline. Without it ffmpeg moves each line up or down with the height of its letters.
    """
    size = caption.size
    texts = [
        (
            f"drawtext=fontfile={font}:textfile={file}:expansion=none:fontsize={size}:x=(w-text_w)/2",
            caption.y + round(index * size * LINE_HEIGHT),
        )
        for index, file in enumerate(files)
    ]
    boxes: list[str] = []
    if color := caption.box_color:
        padding = f"{round(size * BOX_PADDING_Y)}|{round(size * BOX_PADDING_X)}"
        box = f"fontcolor={color}:box=1:boxcolor={color}:boxborderw={padding}:boxh={round(size * LINE_HEIGHT)}"
        boxes = [f"{text}:y={top}:y_align=font:{box}:enable={enable}" for text, top in texts]
    letters = f"y_align=baseline:fontcolor={caption.color}:enable={enable}"
    return boxes + [f"{text}:y={top + round(size * BASELINE)}:{letters}" for text, top in texts]


def _name(number: int, caption: captions.Caption) -> str:
    words = " ".join(caption.text.split())
    return f"caption {number} '{words if len(words) <= NAME_LENGTH else words[:NAME_LENGTH].rstrip() + '...'}'"


def _padding(style: Captions, ratio: float) -> int:
    return round(style.size * ratio) if style.box_color else 0


def _blocks(style: Captions, items: list[captions.Caption]) -> list[Element]:
    """Return the place of each caption that has text, with its box. The width is an estimate, as for a scene."""
    side, above = _padding(style, BOX_PADDING_X), _padding(style, BOX_PADDING_Y)
    blocks: list[Element] = []
    for number, caption in enumerate(items, start=1):
        if lines := _lines(caption):
            width = round(max(map(len, lines)) * style.size * CHAR_WIDTH_RATIO) + 2 * side
            height = round(len(lines) * style.size * LINE_HEIGHT) + 2 * above
            left = (LAYOUT_SIZE[0] - width) / 2
            blocks.append(Element(_name(number, caption), left, width, style.y - above, height))
    return blocks


def _frame_problems(style: Captions, blocks: list[Element]) -> list[str]:
    """Check only the caption with the most lines, because every caption starts at the same ``y``."""
    if not blocks:
        return []
    tallest = max(blocks, key=lambda block: block.height or 0)
    height, above = round(tallest.height or 0), _padding(style, BOX_PADDING_Y)
    lowest = LAYOUT_SIZE[1] - height + above
    if lowest < above:
        return [f"{tallest.name} is {height} px high, more than the frame, use fewer lines or a smaller size"]
    if not above <= style.y <= lowest:
        return [f"captions: y is {style.y}, it must be from {above} to {lowest} px to keep {tallest.name} in the frame"]
    return []


def _layout_problems(style: Captions, items: list[captions.Caption]) -> list[str]:
    if not MIN_TEXT_SIZE <= style.size <= MAX_TEXT_SIZE:
        return [f"captions: size is {style.size}, it must be from {MIN_TEXT_SIZE} to {MAX_TEXT_SIZE} px"]
    blocks = _blocks(style, items)
    edges = [edge for block in blocks for edge in violations([block])[:1]]
    advice = "put a line break in its text or use a smaller size"
    return _frame_problems(style, blocks) + [f"{edge}, {advice}" for edge in edges]


def _character_problems(items: list[captions.Caption], font: str, root: Path) -> list[str]:
    """Compare the captions with their font. A font that cannot be read already has its own message."""
    with suppress(FontError):
        load_font(root / font)
        return [f"captions: {problem}" for problem in captions.font_problems(items, root, [font])]
    return []


def _load(file: str, root: Path) -> tuple[list[captions.Caption], list[str]]:
    path = root / file
    if path.suffix.lower() != ".json" or not path.is_file():
        advice = "give the path to a captions.json, `reels captions` makes it from an SRT file"
        return [], [f"missing captions file: {file} ({advice})"]
    try:
        items = captions.load(path)
    except SpecError as error:
        return [], error.problems
    return items, [] if items else [f"{path.name}: the file has no captions"]


def caption_problems(spec: FilmSpec, root: Path) -> list[str]:
    """Return every rule that the captions of a text film break, in their file and in their style."""
    style = spec.captions
    if style is None:
        return []
    items, problems = _load(style.file, root)
    found = captions.text_problems(items) + captions.timing_problems(items, spec.duration_s)
    problems += [f"{Path(style.file).name}: {problem}" for problem in found]
    return problems + _character_problems(items, style.font or spec.font, root) + _layout_problems(style, items)


def covered_captions(spec: FilmSpec, root: Path, platform: Platform) -> list[str]:
    """List captions under the interface of a platform. Those with the same number of lines share one message."""
    if spec.captions is None or spec.composition is not None:
        return []
    items, _ = _load(spec.captions.file, root)
    rows: dict[float | None, list[Element]] = {}
    for block in _blocks(spec.captions, items):
        rows.setdefault(block.height, []).append(block)
    named = [
        replace(first, name=f"{first.name} and {len(others)} more") if others else first
        for first, *others in rows.values()
    ]
    return [f"{problem}, change y or size of the captions" for problem in covered(named, platform)]
