from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from reelskit.delivery.encoding import COLOR_TAGS
from reelskit.delivery.profiles import Quality
from reelskit.delivery.timing import Span
from reelskit.motion.camera import Camera, MotionError

SEGMENT_ENDING = ".nut"
FRAME_NAME = "frame-%05d.png"
FRAME_FILES = "frame-*.png"
CHECKED_MOMENTS = 5
NAMED_ELEMENTS = 3
PNG_COLOR_TYPE = 25
PNG_WITHOUT_ALPHA = 2
VP9_CRF: Mapping[str, int] = {"draft": 40, "standard": 20, "master": 12}
_BROADCAST = f"scale=out_color_matrix=bt709:out_range=tv,format={{}},{COLOR_TAGS}"


@dataclass(frozen=True, slots=True)
class Overlay:
    """File format that keeps the transparency of a film. A format without ``sound`` is a folder of pictures."""

    name: str
    ending: str
    label: str
    filters: str
    sound: tuple[str, ...]
    encoder: Callable[[Quality], tuple[str, ...]] = field(repr=False)


def _prores(_: Quality) -> tuple[str, ...]:
    return ("-c:v", "prores_ks", "-profile:v", "4444", "-alpha_bits", "16", "-vendor", "apl0")


def _vp9(quality: Quality) -> tuple[str, ...]:
    speed = ("-deadline", "good", "-cpu-used", "4" if quality.name == "draft" else "2", "-row-mt", "1")
    return ("-c:v", "libvpx-vp9", "-crf", str(VP9_CRF[quality.name]), "-b:v", "0", "-auto-alt-ref", "0", *speed)


def _png(_: Quality) -> tuple[str, ...]:
    return ("-c:v", "png", "-pred", "mixed")


OVERLAYS = {
    overlay.name: overlay
    for overlay in (
        Overlay("mov", ".mov", "ProRes 4444", _BROADCAST.format("yuva444p10le"), ("-c:a", "pcm_s24le"), _prores),
        Overlay("webm", ".webm", "WebM VP9", _BROADCAST.format("yuva420p"), ("-c:a", "libopus", "-b:a", "192k"), _vp9),
        Overlay("png", ".frames", "PNG sequence", "scale,format=rgba", (), _png),
    )
}


def _average(samples: int) -> str:
    """Average the samples of a frame. Without the weight of their alpha, empty points would darken blurred edges.

    Chrome keeps a picture as 8-bit colors that are already multiplied, so that step in 8 bits loses nothing.
    """
    if samples == 1:
        return ""
    return (
        f"premultiply=inplace=1,format=gbrap16le,tmix=frames={samples},select='eq(mod(n,{samples}),{samples - 1})',"
        "unpremultiply=inplace=1,"
    )


def segment_arguments(fps: int, samples: int) -> list[str]:
    """Read PNG pictures and average the samples of each frame into a lossless segment.

    Chrome leaves the alpha out of a picture without a transparent point. The filters must not start again there.
    """
    return [
        *("-f", "image2pipe", "-c:v", "png", "-framerate", str(fps), "-reinit_filter", "0", "-i", "-"),
        *("-vf", f"scale,format=gbrap,{_average(samples)}setpts=N/({fps}*TB)", "-fps_mode", "passthrough"),
        *("-c:v", "ffv1"),
    ]


def target_arguments(overlay: Overlay, quality: Quality, span: Span, target: Path) -> list[str]:
    """Return the encoder and the file. Pictures keep the number of their frame in the whole film."""
    arguments = ["-abort_on", "empty_output", *overlay.encoder(quality), "-r", str(span.fps)]
    if overlay.sound:
        return [*arguments, str(target)]
    pictures = f"{str(target).replace('%', '%%')}/{FRAME_NAME}"
    return [*arguments, "-start_number", str(span.first), "-f", "image2", pictures]


@cache
def _script() -> str:
    return Path(__file__).with_name("solid_background.js").read_text(encoding="utf-8")


def is_solid(picture: bytes) -> bool:
    """Tell whether a PNG from Chrome has no transparent point. Such a picture is saved without its alpha channel."""
    return picture[PNG_COLOR_TYPE] == PNG_WITHOUT_ALPHA


def _checked_moments(span: Span) -> list[float]:
    count = min(CHECKED_MOMENTS, len(span.frames))
    return [span.frames[int((index + 0.5) * len(span.frames) / count)] / span.fps for index in range(count)]


def is_transparent(camera: Camera, span: Span) -> bool:
    """Tell whether a part of the film shows its background at one of the checked moments."""
    return not all(is_solid(camera.shoot(moment)) for moment in _checked_moments(span))


def solid_moments(camera: Camera, span: Span) -> list[float]:
    """Return the checked moments without a transparent point. A film that is never transparent is refused."""
    moments = _checked_moments(span)
    solid = [moment for moment in moments if is_solid(camera.shoot(moment))]
    if len(solid) < len(moments):
        return solid
    names = ", ".join(camera.ask(solid[0], _script())[:NAMED_ELEMENTS])
    cause = f"{names}. Remove its background" if names else "something. Look for a canvas or a pseudo-element"
    raise MotionError(f"--transparent needs a page without a solid background, but this one is covered by {cause}")
