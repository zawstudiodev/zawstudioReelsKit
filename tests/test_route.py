from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.motion import route_points
from reelskit.standards import ROUTE_HEIGHT, ROUTE_PADDING, ROUTE_WIDTH

GPX = """<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>
<trkpt lat="50.0" lon="19.0"/><trkpt lat="51.0" lon="20.0"/><trkpt lat="52.0" lon="21.0"/>
</trkseg></trk></gpx>"""
OUTLINE = {"type": "Polygon", "coordinates": [[[14, 49], [24, 49], [24, 55], [14, 55], [14, 49]]]}


class RouteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.folder / "ride.gpx").write_text(GPX, encoding="utf-8")
        (self.folder / "land.geojson").write_text(json.dumps(OUTLINE), encoding="utf-8")

    def run_route(self, *options: str) -> int:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            return main(["route", str(self.folder / "ride.gpx"), "--out", str(self.folder / "route.json"), *options])

    def test_route_and_outline_fit_into_the_box(self) -> None:
        outline = str(self.folder / "land.geojson")
        self.assertEqual(self.run_route("--credit", "© Someone", "--outline", outline), 0)
        data = json.loads((self.folder / "route.json").read_text(encoding="utf-8"))
        self.assertEqual(data["credit"], "© Someone")
        (route,), (shape,) = data["route"], data["outline"]
        self.assertGreater(route[0][1], route[-1][1])
        for x, y in route + shape:
            self.assertTrue(ROUTE_PADDING - 0.1 <= x <= ROUTE_WIDTH - ROUTE_PADDING + 0.1)
            self.assertTrue(ROUTE_PADDING - 0.1 <= y <= ROUTE_HEIGHT - ROUTE_PADDING + 0.1)

    def test_the_credit_cannot_be_left_out(self) -> None:
        with self.assertRaises(SystemExit):
            self.run_route()
        self.assertNotEqual(self.run_route("--credit", "  "), 0)
        self.assertFalse((self.folder / "route.json").exists())

    def test_points_on_a_straight_line_are_dropped_and_bends_stay(self) -> None:
        points = [(0.0, 0.0), (5.0, 0.2), (10.0, 0.0), (10.0, 10.0)]
        self.assertEqual(route_points.simplify(points), [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)])

    def test_a_file_without_a_line_is_refused(self) -> None:
        (self.folder / "point.geojson").write_text('{"type":"Point","coordinates":[1,2]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no line"):
            route_points.read_lines(self.folder / "point.geojson")
        (self.folder / "bad.gpx").write_text("<gpx", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not a readable"):
            route_points.read_lines(self.folder / "bad.gpx")
