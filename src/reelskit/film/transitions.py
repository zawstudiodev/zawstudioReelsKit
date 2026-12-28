"""Changes between the scenes of a text film.

The scenes between two changes are drawn on their own canvas, and ``xfade`` mixes each canvas with the next one. The mix
starts with the new scene and the old pictures stay under it for as long as it lasts, so the film keeps its length.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from reelskit.delivery.timing import first_frame
from reelskit.film.scene import Scene

XFADE = {"fade": "fade", "slide": "coverleft", "wipe": "wipeleft", "zoom": "zoomin", "push": "slideleft"}


@dataclass(frozen=True, slots=True)
class Cut:
    """Change at ``frame`` that lasts ``frames``."""

    frame: int
    frames: int
    type: str


def cuts(scenes: Sequence[Scene], fps: int) -> list[Cut]:
    """Return the changes in the order of the film. Of scenes that start together, the first one counts."""
    found: dict[int, Cut] = {}
    for scene in scenes:
        if (change := scene.transition) is not None:
            frame = scene.frames(fps).start
            found.setdefault(frame, Cut(frame, max(first_frame(change.length, fps), 1), change.type))
    return [found[frame] for frame in sorted(found)]


def part_of(scene: Scene, changes: Sequence[Cut], fps: int) -> int:
    """Return how many changes happen up to the start of the scene, which is the number of its canvas."""
    return sum(change.frame <= scene.frames(fps).start for change in changes)


def held_until(scene: Scene, changes: Sequence[Cut], fps: int) -> int | None:
    """Return the frame up to which a scene stays under the change that replaces it, or None."""
    number = part_of(scene, changes, fps)
    if number == len(changes):
        return None
    change = changes[number]
    return change.frame + change.frames if scene.frames(fps).stop >= change.frame else None


def chains(changes: Sequence[Cut], labels: Sequence[str], fps: int) -> tuple[list[str], str]:
    """Return the chains that mix the canvases, and the label of the finished picture."""
    result = labels[0]
    found: list[str] = []
    for number, (change, label) in enumerate(zip(changes, labels[1:], strict=True), start=1):
        found.append(f"[{label}]trim=start_frame={change.frame},setpts=PTS-STARTPTS[late{number}]")
        mix = (
            f"xfade=transition={XFADE[change.type]}:duration={change.frames / fps:.6f}:offset={change.frame / fps:.6f}"
        )
        found.append(f"[{result}][late{number}]{mix}[mix{number}]")
        result = f"mix{number}"
    return found, result


def problems(scenes: Sequence[Scene]) -> list[str]:
    """Name each change whose new scene starts while an earlier scene is still on screen."""
    found: list[str] = []
    for index, scene in enumerate(scenes, start=1):
        if scene.transition is None:
            continue
        crossing = [number for number, other in enumerate(scenes, start=1) if other.start < scene.start < other.end]
        if crossing:
            found.append(
                f"the transition of scene {index} starts while scene {crossing[0]} is on screen, "
                f"end scene {crossing[0]} at {scene.start:g} s"
            )
    return found
