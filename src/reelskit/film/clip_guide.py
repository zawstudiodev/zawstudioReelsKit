"""Checks the points of a clip with a camera against its video, and names the ones that an app covers."""

from __future__ import annotations

from collections.abc import Iterator
from math import ceil

from reelskit.film.clip_camera import Aim, shown_height
from reelskit.film.clip_layout import Window
from reelskit.film.screen_zoom import FILE_NAME, Clock, Point
from reelskit.film.spec import Clip, GuidedClip, PlacedLayout, Scene


def guide_problems(clip: Clip, duration: float) -> list[str]:
    """Return what the camera of a clip misses. Times after the end of the video are not reached."""
    if clip.fit != "zoom":
        return []
    if not isinstance(clip, GuidedClip):
        return [
            f"no points for {clip.file} in data/{FILE_NAME}, write them by hand or take them from a click log: "
            "reels zoom <project>"
        ]
    recording = clip.recording
    wanted = {"ring_color": ("clicks", recording.clicks), "cursor_scale": ("cursor", recording.cursor)}
    problems = [
        f"{field}: {clip.file} has no {name} in data/{FILE_NAME}"
        for field, (name, marks) in wanted.items()
        if getattr(clip, field) is not None and not marks
    ]
    late = [number for number, point in enumerate(recording.points, start=1) if point.time > duration]
    if late:
        point = recording.points[late[0] - 1]
        problems.append(
            f"point {late[0]} of {clip.file} in data/{FILE_NAME} is at {point.time:g} s, after the end of the video "
            f"at {duration:.2f} s"
        )
    return problems


def arrivals(scene: Scene, slot: int, fps: int) -> Iterator[tuple[int, Point]]:
    """Return the points that a slot shows, with the frame of the film at which the camera is there."""
    clip, frames = scene.clips[slot], scene.frames(fps)
    if isinstance(clip, GuidedClip):
        clock = Clock(clip.from_s, fps)
        for point in clip.recording.points:
            if (frame := frames.start + ceil(clock.frame(point.time))) in frames:
                yield frame, point


def _window(layout: PlacedLayout, slot: int, second: float) -> Window:
    return next(stage for stage in reversed(layout.stages) if stage.start <= second).windows[slot]


def covered_points(scene: Scene, slot: int, fps: int, shape: float, height: int) -> list[tuple[float, int]]:
    """Return the times at which an app covers the point of the camera, and the height of the point in the frame."""
    if not isinstance(scene.layout, PlacedLayout):
        return []
    zones = scene.layout.zones
    free = range(zones.top, height - zones.bottom + 1)
    found: list[tuple[float, int]] = []
    for frame, point in arrivals(scene, slot, fps):
        window = _window(scene.layout, slot, frame / fps)
        y = shown_height(Aim(point.x, point.y, point.zoom), window, shape)
        if window.y < height and y not in free:
            found.append((round(frame / fps, 2), y))
    return found
