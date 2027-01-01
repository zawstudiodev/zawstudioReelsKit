"""A neutral interface of a video app over a film. It has no logo, name or picture of any platform."""

from __future__ import annotations

import shutil
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.runner import run_ffmpeg
from reelskit.delivery.video_input import picture_input, video_input
from reelskit.film.font import load_font
from reelskit.project.canvas import choose_font, text_width, wrap
from reelskit.work_folder import work_folder

WIDTH, HEIGHT = 1080, 1920
SHOWN_WIDTH, SHOWN_HEIGHT = 540, 960
GAP = 24
FILM_SECONDS = 15
ACCOUNT = "Your account"
SAMPLE_TEXT = (
    "A description of the usual length, with a few words about the film, a question to the people who watch it "
    "and some hashtags at the end #example #video #today"
)
_TEXT_LEFT, _TEXT_WIDTH, _TEXT_SIZE, _LINE = 36, 820, 36, 48
_BUTTON_X, _SHADE_TOP = 1000, 1150
_WHITE = (255, 255, 255, 235)
_NOT_DRAWN = "\u2022"

type Shape = Callable[[float, float], bool]


@dataclass(frozen=True, slots=True)
class Layout:
    """Places of one interface in pixels of 1080 x 1920. ``lines`` is how much of a description stays open."""

    header: tuple[tuple[str, int, float], ...]
    buttons: tuple[tuple[str, str, int], ...]
    navigation: tuple[str, ...]
    navigation_height: int
    lines: int
    action: str
    sound: bool


INTERFACES = {
    "tiktok": Layout(
        (("Following", 400, 0.5), ("For You", 660, 0.5)),
        (("heart", "Like", 990), ("bubble", "Comment", 1140), ("flag", "Save", 1290), ("arrow", "Share", 1440)),
        ("Home", "Friends", "Create", "Inbox", "Profile"),
        150,
        4,
        "",
        True,
    ),
    "instagram": Layout(
        (("Reels", 36, 0.0),),
        (("heart", "Like", 1010), ("bubble", "Comment", 1160), ("arrow", "Share", 1310), ("dots", "More", 1460)),
        ("Home", "Reels", "Send", "Search", "Profile"),
        130,
        3,
        "Follow",
        True,
    ),
    "youtube": Layout(
        (("Shorts", 36, 0.0), ("Search", 940, 0.5)),
        (("heart", "Like", 960), ("bubble", "Comment", 1110), ("arrow", "Share", 1260), ("dots", "Remix", 1410)),
        ("Home", "Shorts", "Create", "Subscriptions", "You"),
        150,
        3,
        "Subscribe",
        False,
    ),
}


class Overlay:
    """Transparent picture of 1080 x 1920 with flat shapes, in the pixel format ``rgba``."""

    def __init__(self) -> None:
        self.pixels = bytearray(WIDTH * HEIGHT * 4)

    def rectangle(self, left: int, top: int, width: int, height: int, color: tuple[int, int, int, int]) -> None:
        for row in range(max(top, 0), min(top + height, HEIGHT)):
            start = (row * WIDTH + max(left, 0)) * 4
            self.pixels[start : (row * WIDTH + min(left + width, WIDTH)) * 4] = bytes(color) * (
                min(left + width, WIDTH) - max(left, 0)
            )

    def shape(self, x: int, y: int, reach: int, inside: Shape) -> None:
        """Fill a white shape around a point. ``inside`` gets a place from -1 to 1 and tells if it belongs to it."""
        red, green, blue, alpha = _WHITE
        for row in range(y - reach, y + reach):
            for column in range(x - reach, x + reach):
                found = sum(
                    inside((column + right - x) / reach, (row + down - y) / reach)
                    for right in (0.25, 0.75)
                    for down in (0.25, 0.75)
                )
                if found:
                    start = (row * WIDTH + column) * 4
                    self.pixels[start : start + 4] = bytes((red, green, blue, alpha * found // 4))


def _heart(x: float, y: float) -> bool:
    x, y = x * 1.2, -y * 1.2 + 0.1
    return (x * x + y * y - 1) ** 3 - x * x * y**3 <= 0


def _bubble(x: float, y: float) -> bool:
    tail = 0.3 < y < 1 and 0.1 < x < 1.25 - y
    return (x / 0.95) ** 2 + ((y + 0.1) / 0.8) ** 2 <= 1 or tail


def _flag(x: float, y: float) -> bool:
    return abs(x) <= 0.6 and -0.9 <= y <= 0.9 - max(0.0, 0.6 - abs(x))


def _arrow(x: float, y: float) -> bool:
    head = 0.05 <= x <= 0.95 and abs(y + 0.2) <= 0.95 - x
    tail = -0.9 <= x <= 0.1 and -0.45 <= y <= 0.75 and ((x - 0.35) / 1.25) ** 2 + ((y - 0.75) / 1.2) ** 2 >= 1
    return head or tail


def _dots(x: float, y: float) -> bool:
    return any((x - middle) ** 2 + y**2 <= 0.05 for middle in (-0.65, 0.0, 0.65))


def _ring(x: float, y: float) -> bool:
    return 0.72 <= x * x + y * y <= 1


_ICONS: dict[str, Shape] = {"heart": _heart, "bubble": _bubble, "flag": _flag, "arrow": _arrow, "dots": _dots}


@dataclass(frozen=True, slots=True)
class _Words:
    text: str
    x: int
    y: int
    size: int
    anchor: float = 0

    def filter(self, file: str) -> str:
        place = f"x={self.x}-text_w*{self.anchor:g}:y={self.y}-ascent"
        look = f"fontsize={self.size}:fontcolor=white:shadowcolor=black@0.55:shadowx=2:shadowy=2"
        return f"drawtext=fontfile=font:textfile={file}:expansion=none:{look}:{place}"


def description_lines(text: str, lines: int) -> list[str]:
    """Return the lines of a post text that stay open over the film."""
    found = wrap(" ".join(text.split()), _TEXT_WIDTH, _TEXT_SIZE, lines)
    return [*found[:-1], f"{found[-1].removesuffix('…')}… more"] if found and found[-1].endswith("…") else found


def _draw(layout: Layout, text: str) -> tuple[Overlay, list[_Words]]:
    overlay, words = Overlay(), []
    for row in range(_SHADE_TOP, HEIGHT):
        overlay.rectangle(0, row, WIDTH, 1, (0, 0, 0, 150 * (row - _SHADE_TOP) // (HEIGHT - _SHADE_TOP)))
    for label, x, anchor in layout.header:
        words.append(_Words(label, x, 150, 44, anchor))
    for icon, label, y in layout.buttons:
        overlay.shape(_BUTTON_X, y, 42, _ICONS[icon])
        words.append(_Words(label, _BUTTON_X, y + 80, 28, 0.5))
    bar = HEIGHT - layout.navigation_height
    overlay.rectangle(0, bar, WIDTH, layout.navigation_height, (0, 0, 0, 255))
    for index, label in enumerate(layout.navigation):
        x = WIDTH * (2 * index + 1) // (2 * len(layout.navigation))
        overlay.shape(x, bar + 42, 22, _ring)
        words.append(_Words(label, x, bar + 100, 26, 0.5))
    overlay.rectangle(0, bar - 12, WIDTH, 4, (255, 255, 255, 80))
    baseline = bar - 40
    if layout.sound:
        words.append(_Words(f"Original sound - {ACCOUNT}", _TEXT_LEFT, baseline, 32))
        baseline -= 60
    for line in reversed(description_lines(text, layout.lines)):
        words.append(_Words(line, _TEXT_LEFT, baseline, _TEXT_SIZE))
        baseline -= _LINE
    overlay.shape(_TEXT_LEFT + 34, baseline - 24, 34, _ring)
    words.append(_Words(ACCOUNT, _TEXT_LEFT + 84, baseline - 12, 38))
    if layout.action:
        left = _TEXT_LEFT + 84 + text_width(ACCOUNT, 38) + 24
        width = text_width(layout.action, 32) + 40
        for top, height in ((baseline - 56, 3), (baseline + 3, 3)):
            overlay.rectangle(left, top, width, height, _WHITE)
        for side in (left, left + width - 3):
            overlay.rectangle(side, baseline - 56, 3, 62, _WHITE)
        words.append(_Words(layout.action, left + width // 2, baseline - 14, 32, 0.5))
    return overlay, words


def save_overlay(interface: str, text: str, out: Path) -> list[str]:
    """Save the interface with this post text as a transparent PNG.

    Return the characters that the font of the picture cannot draw, such as emoji. Each is shown as a dot.
    """
    overlay, words = _draw(INTERFACES[interface], unicodedata.normalize("NFC", text))
    font = choose_font(word.text for word in words)
    missing = load_font(font).missing("".join(word.text for word in words))
    dots = str.maketrans(dict.fromkeys(missing, _NOT_DRAWN))
    source = ("-f", "rawvideo", "-pix_fmt", "rgba", "-video_size", f"{WIDTH}x{HEIGHT}", "-i", "-")
    with work_folder("reels-interface-") as folder:
        shutil.copyfile(font, folder / "font")
        for index, word in enumerate(words):
            (folder / f"{index}.txt").write_text(word.text.translate(dots), encoding="utf-8")
        filters = ",".join(word.filter(f"{index}.txt") for index, word in enumerate(words))
        result = ("-vf", filters, "-frames:v", "1", "-update", "1", "-pix_fmt", "rgba", out.absolute())
        run_ffmpeg(*source, *result, data=bytes(overlay.pixels), folder=folder)
    return missing


def _progress(layout: Layout) -> int:
    return HEIGHT - layout.navigation_height - 12


def save_picture(interface: str, overlay: Path, moments: Sequence[tuple[Path, float]], out: Path) -> Path:
    """Save the frames under the interface side by side. Each frame comes with its place in the film, 0 to 1."""
    top, count = _progress(INTERFACES[interface]), len(moments)
    inputs: list[str] = []
    graph = [f"[{count}]split={count}" + "".join(f"[u{index}]" for index in range(count))]
    for index, (frame, part) in enumerate(moments):
        inputs += picture_input(frame)
        bar = f"drawbox=x=0:y={top}:w={max(1, round(WIDTH * part))}:h=4:color=white:t=fill"
        shown = f"scale={SHOWN_WIDTH}:{SHOWN_HEIGHT},pad={SHOWN_WIDTH + GAP}:{SHOWN_HEIGHT}:0:0:white"
        graph.append(f"[{index}]scale={WIDTH}:{HEIGHT}[f{index}]")
        graph.append(f"[f{index}][u{index}]overlay,{bar},{shown}[s{index}]")
    joined = "".join(f"[s{index}]" for index in range(count))
    stack = f"hstack=inputs={count}," if count > 1 else ""
    graph.append(f"{joined}{stack}crop=iw-{GAP}:ih:0:0")
    out.parent.mkdir(parents=True, exist_ok=True)
    one = ("-frames:v", "1", "-update", "1")
    run_ffmpeg(*inputs, *picture_input(overlay), "-filter_complex", ";".join(graph), *one, out)
    return out


def save_film(interface: str, overlay: Path, film: Path, seconds: float, out: Path) -> Path:
    """Save the start of a finished film under the interface, at half size, with its sound."""
    top = _progress(INTERFACES[interface])
    graph = (
        f"[0:v]scale={WIDTH}:{HEIGHT}[f];[f][1:v]overlay[o];color=white:s={WIDTH}x4[bar];"
        f"[o][bar]overlay=x='-{WIDTH}+{WIDTH}*t/{seconds:.3f}':y={top}:eval=frame:shortest=1,"
        f"scale={SHOWN_WIDTH}:{SHOWN_HEIGHT},format=yuv420p[v]"
    )
    encode = ("-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-movflags", "+faststart")
    out.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        *video_input(film),
        *picture_input(overlay),
        *("-filter_complex", graph, "-map", "[v]", "-map", "0:a:0?", "-t", f"{FILM_SECONDS}"),
        *encode,
        out,
    )
    return out
