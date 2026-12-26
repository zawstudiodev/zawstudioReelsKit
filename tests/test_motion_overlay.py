import unittest
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import QUALITIES
from reelskit.delivery.timing import Span
from reelskit.motion.camera import Camera, MotionError
from reelskit.motion.overlay import OVERLAYS, segment_arguments, solid_moments, target_arguments

HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\x00\x00\x04\x38\x00\x00\x07\x80\x08"
CLEAR, SOLID = HEADER + b"\x06", HEADER + b"\x02"


class FakeCamera(Camera):
    """Camera without a browser. The picture is solid from one moment to another."""

    def __init__(self, start: float, end: float, names: list[str]) -> None:
        self.solid, self.names, self.asked = (start, end), names, list[float]()

    def shoot(self, time: float) -> bytes:
        return SOLID if self.solid[0] <= time < self.solid[1] else CLEAR

    def ask(self, time: float, script: str, argument: Any = None) -> Any:
        self.asked.append(time)
        return self.names


class SolidBackgroundTests(unittest.TestCase):
    def test_film_with_empty_places_passes(self) -> None:
        self.assertEqual(solid_moments(FakeCamera(9, 9, []), Span(0, 120, 30)), [])

    def test_solid_part_is_reported_with_its_moments(self) -> None:
        camera = FakeCamera(1, 2.5, ["div.wipe"])
        self.assertEqual(solid_moments(camera, Span(0, 120, 30)), [1.2, 2])
        self.assertEqual(camera.asked, [])

    def test_solid_film_is_refused_with_the_name_of_the_element(self) -> None:
        for names, expected in (
            (["body", "main#stage"], "covered by body, main#stage. Remove its background"),
            (["a", "b", "c", "d"], "covered by a, b, c. Remove"),
            ([], "covered by something. Look for a canvas or a pseudo-element"),
        ):
            with self.subTest(names=names), self.assertRaises(MotionError) as error:
                solid_moments(FakeCamera(0, 9, names), Span(30, 33, 30))
            self.assertIn(expected, str(error.exception))


class ArgumentTests(unittest.TestCase):
    def test_samples_are_weighted_by_their_alpha(self) -> None:
        filters = segment_arguments(30, 16)[segment_arguments(30, 16).index("-vf") + 1]
        steps = [filters.index(step) for step in ("premultiply=", "tmix=frames=16", "unpremultiply=")]
        self.assertEqual(steps, sorted(steps))

    def test_single_sample_is_not_averaged(self) -> None:
        self.assertNotIn("tmix", " ".join(segment_arguments(30, 1)))

    def test_opaque_picture_does_not_restart_the_filters(self) -> None:
        arguments = segment_arguments(30, 16)
        self.assertLess(arguments.index("-reinit_filter"), arguments.index("-i"))
        self.assertEqual(arguments[arguments.index("-reinit_filter") + 1], "0")

    def test_pictures_keep_the_number_of_their_frame(self) -> None:
        arguments = target_arguments(OVERLAYS["png"], QUALITIES["draft"], Span(45, 60, 30), Path("50% off"))
        self.assertEqual(arguments[arguments.index("-start_number") + 1], "45")
        self.assertEqual(arguments[-1], "50%% off/frame-%05d.png")

    def test_every_quality_has_its_own_setting_for_the_web(self) -> None:
        values = []
        for quality in QUALITIES.values():
            arguments = target_arguments(OVERLAYS["webm"], quality, Span(0, 1, 30), Path("title.webm"))
            values.append(int(arguments[arguments.index("-crf") + 1]))
        self.assertEqual(values, sorted(set(values), reverse=True))
