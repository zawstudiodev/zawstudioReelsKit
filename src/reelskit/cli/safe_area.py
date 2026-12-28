from __future__ import annotations

from collections.abc import Sequence
from functools import partial
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.platform_label import labelled
from reelskit.cli.ratio import Found, as_option, is_other
from reelskit.delivery.profiles import Platform, Ratio, strictest
from reelskit.delivery.settings import engine_file, read_json, target_platform
from reelskit.motion import caption_places
from reelskit.motion.camera import Camera, MotionError
from reelskit.motion.render import survey
from reelskit.motion.safe_area import (
    Edge,
    Moment,
    look,
    lost_texts,
    moment_at,
    outside_at,
    problems,
    shown_texts,
    texts_outside,
)
from reelskit.motion.spec import MotionSpec, load_spec
from reelskit.project import readability
from reelskit.project.params import NOTHING, Given
from reelskit.shell import quoted
from reelskit.standards import OUTSIDE_LIMIT_S


def _values(ratio: Ratio, edge: Edge) -> dict[str, object]:
    place = {"side": edge.side, "outside_px": edge.distance, "at_s": edge.time}
    return {"ratio": ratio.name, "text": edge.text} | place


def _look_at(path: Path, platform: Platform, ratio: Ratio, given: Given, unreadable: list[str]) -> list[Moment]:
    """Return the moments for the safe area, and add the texts that are too small or too short on the screen."""
    spec = load_spec(path, ratio, given)

    def inspect(camera: Camera) -> list[Moment]:
        report_blocked(camera.blocked_captions())
        moments = look(spec, camera, platform.zones_for(ratio))
        unreadable.extend(readability.problems(shown_texts(spec, camera), (spec.width, spec.height)))
        return moments

    return survey(spec, Path.cwd(), inspect)


def _measured(project: Path, platform: Platform, ratio: Ratio, moments: Sequence[Moment]) -> list[Edge] | None:
    """Return the texts outside the safe area. None means that the page has no text to measure."""
    frames = f"`reels frames {quoted(project.as_posix())}{as_option(project, ratio)} --zones`"
    if any(moment.unread for moment in moments):
        print(f"Note: text in the iframe or the shadow root of the film page is not checked, look at it with {frames}.")
    if not any(moment.boxes for moment in moments):
        advice = f"look at text in a canvas or a picture with {frames}"
        print(f"Note: the film page has no text that the browser can measure, {advice}.")
        return None
    found = texts_outside(moments, platform, ratio)
    if not found:
        shape = f"{ratio.name}: " if is_other(project, ratio) else ""
        console.success(f"{shape}no text stays outside the safe area for {OUTSIDE_LIMIT_S:g} s")
    return found


def film_problems(project: Path, ratios: Sequence[Ratio], given: Given = NOTHING) -> Found:
    """Look at the page of an animated film in a browser and return the texts that stay outside the safe area."""
    path = engine_file(project)
    if path is None or path.name != "motion.json":
        console.provide(texts_outside=None)
        print("Note: --deep looks at the page of an animated film, and this project has no motion.json.")
        return {ratio: [] for ratio in ratios}
    platform = target_platform(read_json(path.with_name("reel.json")))
    seen = {}
    for ratio in ratios:
        unreadable: list[str] = []
        seen[ratio] = _look_at(path, platform, ratio, given, unreadable)
        for problem in unreadable:
            console.warning(f"{ratio.name}: {problem}" if is_other(project, ratio) else problem)
    found = {ratio: _measured(project, platform, ratio, moments) for ratio, moments in seen.items()}
    for ratio in ratios[1:]:
        for text in lost_texts(seen[ratios[0]], seen[ratio], (ratios[0].name, ratio.name)):
            console.warning(text)
    measured = {ratio: edges for ratio, edges in found.items() if edges is not None}
    values = [_values(ratio, edge) for ratio, edges in measured.items() for edge in edges]
    console.provide(texts_outside=values if measured else None)
    return {ratio: problems(edges or []) for ratio, edges in found.items()}


def warn_at(spec: MotionSpec, platform: Platform, second: float) -> None:
    """Warn about text of an animated film that the platform covers at one moment, such as the one of a cover."""
    try:
        moment = survey(spec, Path.cwd(), partial(moment_at, spec, second=second))
        found = problems(outside_at(moment, platform, spec.ratio))
    except MotionError as error:
        found = [f"the safe area was not checked: {error}"]
    else:
        if moment.unread or not moment.boxes:
            print(f"Note: the page has text that cannot be measured, look at the cover for {platform.name} yourself.")
    for problem in found:
        console.warning(problem)


def name_unchecked(project: Path, ratios: Sequence[Ratio]) -> None:
    """Tell which shapes of an animated film nobody looked at, because only its page knows where its text is."""
    path = engine_file(project)
    others = ", ".join(ratio.name for ratio in ratios if is_other(project, ratio))
    if others and path is not None and path.name == "motion.json":
        print(f"Note: the text of the film page is not checked for {others}, add --deep to look at it in a browser.")


def report_blocked(blocked: Sequence[tuple[float, float]]) -> None:
    """Warn about the parts of an animated film without a free place for its captions."""
    for problem in caption_places.problems(blocked):
        console.warning(problem)


def warn(spec: MotionSpec, platforms: Sequence[Platform], camera: Camera) -> None:
    """Warn about text outside the safe area during a render. The film may be meant so, so it does not stop.

    One look with the largest zones of all platforms is enough, because reading the boxes of a heavy page takes long.
    """
    zones = strictest(platform.zones_for(spec.ratio) for platform in platforms)
    try:
        moments = look(spec, camera, zones)
        edges = {platform.name: texts_outside(moments, platform, spec.ratio) for platform in platforms}
        found = labelled({name: problems(outside) for name, outside in edges.items()})
        report_blocked(camera.blocked_captions())
    except MotionError as error:
        found = [f"the safe area was not checked: {error}"]
    for problem in found:
        console.warning(problem)
