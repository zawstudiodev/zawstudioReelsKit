"""Checks the points of a clip with a camera against its video, and names the ones that an app covers."""

from __future__ import annotations

from collections.abc import Iterator
from math import ceil

from reelskit.film.clip_camera import Aim, shown_height
from reelskit.film.clip_layout import Window
from reelskit.film.guide_files import FOLLOW, GUIDED_FITS, ZOOM
from reelskit.film.screen_zoom import Clock, Point, Recording
from reelskit.film.spec import Clip, FilmSpec, GuidedClip, PlacedLayout, Scene
from reelskit.film.subject_path import Subject

SOURCES = {ZOOM: "take them from a click log: reels zoom", FOLLOW: "let a face detector find them: reels reframe"}


def guide_problems(clip: Clip, duration: float) -> list[str]:
    """Return what the camera of a clip misses. Times after the end of the video are not reached."""
    if clip.fit not in GUIDED_FITS:
        return []
    file = f"data/{GUIDED_FITS[clip.fit]}"
    if not isinstance(clip, GuidedClip):
        return [f"no points for {clip.file} in {file}, write them by hand or {SOURCES[clip.fit]} <project>"]
    problems = _missing_marks(clip, clip.guide, file) if isinstance(clip.guide, Recording) else []
    points = clip.guide.points
    late = [number for number, point in enumerate(points, start=1) if point.time > duration]
    if late:
        problems.append(
            f"point {late[0]} of {clip.file} in {file} is at {points[late[0] - 1].time:g} s, after the end of the "
            f"video at {duration:.2f} s"
        )
    return problems


def _missing_marks(clip: Clip, recording: Recording, file: str) -> list[str]:
    wanted = {"ring_color": ("clicks", recording.clicks), "cursor_scale": ("cursor", recording.cursor)}
    return [
        f"{field}: {clip.file} has no {name} in {file}"
        for field, (name, marks) in wanted.items()
        if getattr(clip, field) is not None and not marks
    ]


def arrivals(scene: Scene, slot: int, fps: int) -> Iterator[tuple[int, Point]]:
    """Return the points of a zoom that a slot shows, with the frame of the film at which the camera is there."""
    clip, frames = scene.clips[slot], scene.frames(fps)
    if isinstance(clip, GuidedClip) and isinstance(clip.guide, Recording):
        clock = Clock(clip.from_s, fps)
        for point in clip.guide.points:
            if (frame := frames.start + ceil(clock.frame(point.time))) in frames:
                yield frame, point


def _aims(scene: Scene, slot: int, fps: int) -> Iterator[tuple[int, Aim]]:
    """Return what the camera of a slot shows, with the frame of the film. A subject is there from the first frame."""
    for frame, point in arrivals(scene, slot, fps):
        yield frame, Aim(point.x, point.y, point.zoom)
    clip, frames = scene.clips[slot], scene.frames(fps)
    if isinstance(clip, GuidedClip) and isinstance(clip.guide, Subject):
        places = [(max(ceil(frame), 0), aim) for frame, aim in clip.guide.places(Clock(clip.from_s, fps))]
        first = max(sum(frame == 0 for frame, _ in places) - 1, 0)
        yield from ((frames.start + frame, aim) for frame, aim in places[first:] if frame < len(frames))


def slot_name(scene: int, slot: int, slots: int) -> str:
    """Return how a message names a clip. Scenes and slots count from 1 there."""
    return f"scene {scene + 1}, slot {slot + 1}" if slots > 1 else f"scene {scene + 1}"


def unsearched_parts(spec: FilmSpec) -> list[str]:
    """Name every clip whose path was found in another part of the video than the shown one.

    A video may end one frame before its scene, so nobody can search its last frame.
    """
    notes: list[str] = []
    for index, scene in enumerate(spec.scenes):
        for slot, clip in enumerate(scene.clips):
            guide, end = clip.guide if isinstance(clip, GuidedClip) else None, clip.from_s + scene.end - scene.start
            if isinstance(guide, Subject) and not guide.is_searched(clip.from_s, end - 1 / spec.fps):
                notes.append(
                    f"{slot_name(index, slot, len(scene.clips))}: reels reframe did not look at all of {clip.file} "
                    f"from {clip.from_s:g} to {end:g} s, so the crop can miss the subject. Run it again with "
                    "--replace, or add points by hand and delete searched"
                )
    return notes


def _window(layout: PlacedLayout, slot: int, second: float) -> Window:
    return next(stage for stage in reversed(layout.stages) if stage.start <= second).windows[slot]


def covered_points(scene: Scene, slot: int, fps: int, shape: float, height: int) -> list[tuple[float, int]]:
    """Return the times at which an app covers the point of the camera, and the height of the point in the frame."""
    if not isinstance(scene.layout, PlacedLayout):
        return []
    zones = scene.layout.zones
    free = range(zones.top, height - zones.bottom + 1)
    found: list[tuple[float, int]] = []
    for frame, aim in _aims(scene, slot, fps):
        window = _window(scene.layout, slot, frame / fps)
        y = shown_height(aim, window, shape)
        if window.y < height and y not in free:
            found.append((round(frame / fps, 2), y))
    return found
