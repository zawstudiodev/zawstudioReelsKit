import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.film.screen_zoom import Mark
from reelskit.project.click_log import ClickLog, read


def sample(time: float, x: float, y: float, **facts: object) -> dict[str, object]:
    return {"timeMs": time, "cx": x, "cy": y, "visible": True, "interactionType": "move"} | facts


class ClickLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "log.json"

    def read(self, log: object) -> ClickLog:
        self.path.write_text(log if isinstance(log, str) else json.dumps(log), encoding="utf-8-sig")
        return read(self.path)

    def test_samples_of_openscreen(self) -> None:
        samples = [
            sample(1500, 0.4, 0.2, interactionType="click"),
            sample(0, 0.1, 0.1),
            sample(1000, 0.3, 0.3, visible=False),
            sample(2000, 0.5, 0.5, interactionType="mouseup"),
        ]
        cursor = (Mark(0, 0.1, 0.1), Mark(1.5, 0.4, 0.2), Mark(2, 0.5, 0.5))
        for log in ({"version": 2, "samples": samples}, samples):
            with self.subTest(type(log)):
                self.assertEqual(self.read(log), ClickLog((Mark(1.5, 0.4, 0.2),), cursor))

    def test_click_of_cap_gets_the_last_place_of_the_cursor(self) -> None:
        moves = [
            {"time_ms": time, "x": x, "y": 0.5, "cursor_id": "0"} for time, x in ((900, 0.6), (100, 0.2), (500, 0.4))
        ]
        clicks = [
            {"time_ms": time, "down": down} for time, down in ((50, True), (500, True), (600, False), (850, True))
        ]
        found = self.read({"moves": moves, "clicks": clicks})
        self.assertEqual(found.clicks, (Mark(0.5, 0.4, 0.5), Mark(0.85, 0.4, 0.5)))
        self.assertEqual([mark.time for mark in found.cursor], [0.1, 0.5, 0.9])

    def test_own_list_needs_only_clicks(self) -> None:
        clicks = [{"time": 2, "x": 0.5, "y": 1}, {"time": 1, "x": 0, "y": 0, "button": "left"}]
        self.assertEqual(self.read({"clicks": clicks}), ClickLog((Mark(1, 0, 0), Mark(2, 0.5, 1)), ()))

    def test_marks_outside_of_the_screen_and_double_times_are_left_out(self) -> None:
        places = ((-1, 0.5), (1, 1.2), (2, 0.5), (3, 0.1), (3.0004, 0.2))
        clicks = [{"time": time, "x": x, "y": 0.5} for time, x in places]
        self.assertEqual(self.read({"clicks": clicks}).clicks, (Mark(2, 0.5, 0.5), Mark(3, 0.2, 0.5)))

    def test_file_without_clicks_is_refused(self) -> None:
        logs: tuple[Any, ...] = (
            {},
            [],
            4,
            None,
            "{",
            {"samples": [{"timeMs": 1}]},
            {"moves": 3},
            {"clicks": [[1, 2, 3]]},
            [1, 2],
        )
        for log in logs:
            with (
                self.subTest(log),
                self.assertRaisesRegex(ValueError, r"^no clicks in .+log\.json, it must be a log of"),
            ):
                self.read(log)
