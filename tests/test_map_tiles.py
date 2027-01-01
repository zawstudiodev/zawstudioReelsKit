import json
import os
import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen

from map_support import PNG, map_file
from reelskit.motion.map_tiles import MapFile, MapFileError, answer, notes, open_map, read_tile, tile_number
from reelskit.motion.server import serve
from reelskit.motion.spec import MotionSpec
from support import touch

TILES = {(2, x, y): f"{x}/{y}".encode() for x in range(4) for y in range(4)}


class MapFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def save(self, content: bytes, name: str = "town.pmtiles") -> Path:
        """Save a map file. All of them have the same time, as files that replace each other within one moment."""
        file = touch(self.root / "work/assets/maps" / name, content)
        os.utime(file, ns=(1, 1))
        return file

    def assert_refused(self, message: str, content: bytes) -> None:
        with self.assertRaises(MapFileError) as caught:
            open_map(self.save(content, f"{len(list(self.root.rglob('*.pmtiles')))}.pmtiles"))
        self.assertIn(message, str(caught.exception))

    def test_tile_numbers_follow_the_examples_of_the_format(self) -> None:
        examples = {(0, 0, 0): 0, (1, 0, 0): 1, (1, 0, 1): 2, (1, 1, 1): 3, (1, 1, 0): 4, (2, 0, 0): 5}
        for place, number in {**examples, (12, 3423, 1763): 19078479}.items():
            with self.subTest(place=place):
                self.assertEqual(tile_number(*place), number)

    def test_start_of_the_file_says_what_is_on_the_map(self) -> None:
        credit = '<a href="https://example.com">&copy;  Invented\n Town</a>'
        layers = [{"id": "water"}, {"id": "roads"}]
        content = map_file(TILES, bounds=(19.8, 49.9, 20.1, 50.2), attribution=credit, vector_layers=layers)
        found = open_map(self.save(content))
        self.assertEqual((found.kind, found.zooms, found.bounds), ("vector", (2, 2), (19.8, 49.9, 20.1, 50.2)))
        self.assertEqual((found.credit, found.layers), ("© Invented Town", ("water", "roads")))
        empty = open_map(self.save(map_file(TILES, kind=PNG), "pictures.pmtiles"))
        self.assertEqual((empty.kind, empty.credit, empty.layers), ("raster", "", ()))

    def test_every_tile_is_found_in_one_and_in_many_directories(self) -> None:
        for leaf in (0, 1, 5):
            source = open_map(self.save(map_file(TILES, leaf=leaf), f"{leaf}.pmtiles"))
            with self.subTest(leaf=leaf):
                self.assertEqual({place: read_tile(source, *place) for place in TILES}, TILES)

    def test_equal_tiles_that_the_file_holds_once_are_all_found(self) -> None:
        tiles = {place: b"sea" for place in TILES} | {(2, 3, 3): b"land"}
        source = open_map(self.save(map_file(tiles)))
        self.assertEqual({place: read_tile(source, *place) for place in tiles}, tiles)

    def test_tile_that_is_missing_is_an_error_and_not_a_hole(self) -> None:
        some = {place: tile for place, tile in TILES.items() if place != (2, 1, 1)}
        west = (-180.0, -85.0, 0.0, 85.0)
        vector = open_map(self.save(map_file(some, bounds=west)))
        raster = open_map(self.save(map_file(some, bounds=west, kind=PNG), "pictures.pmtiles"))
        self.assertEqual(read_tile(vector, 2, 1, 1), b"")
        failures: tuple[tuple[MapFile, tuple[int, int, int], str], ...] = (
            (raster, (2, 1, 1), "pictures.pmtiles has no tile 2/1/1, so the picture would have a hole"),
            (vector, (2, 2, 1), "town.pmtiles ends before the edge of the picture"),
            (raster, (2, 2, 1), "pictures.pmtiles ends before the edge of the picture"),
            (vector, (3, 0, 0), "town.pmtiles has no tile 3/0/0"),
            (vector, (2, 4, 0), "town.pmtiles has no tile 2/4/0"),
        )
        for source, place, message in failures:
            with self.subTest(message), self.assertRaisesRegex(MapFileError, message):
                read_tile(source, *place)

    def test_file_that_cannot_be_drawn_says_why(self) -> None:
        good = map_file(TILES, attribution="Town")
        self.assert_refused("is not a map in the format PMTiles, version 3", b"PK\3\4")
        self.assert_refused("is not a map in the format PMTiles, version 3", good.replace(b"PMTiles\3", b"PMTiles\2"))
        self.assert_refused("is compressed with brotli, and the kit reads only gzip", map_file(TILES, packings=(3, 2)))
        self.assert_refused("is compressed in an unknown way", map_file(TILES, packings=(2, 9)))
        self.assert_refused("has tiles of an unknown type", map_file(TILES, kind=6))
        self.assert_refused("is damaged or was not fully copied", good[:200])
        self.assert_refused("is damaged or was not fully copied", good.replace(b"\x1f\x8b", b"\0\0"))

    def test_file_that_ends_too_early_names_the_tile(self) -> None:
        source = open_map(self.save(map_file(TILES)[:-10]))
        message = r"town.pmtiles is damaged or was not fully copied, tile 2/3/0 cannot be read"
        self.assertRaisesRegex(MapFileError, message, read_tile, source, 2, 3, 0)

    def test_length_larger_than_the_file_is_refused_without_reading_it(self) -> None:
        good = map_file(TILES)
        huge = (2**62).to_bytes(8, "little")
        self.assert_refused("is damaged or was not fully copied", good[:32] + huge + good[40:])
        source = open_map(self.save(good[:16] + huge + good[24:]))
        self.assertRaisesRegex(MapFileError, "tile 2/0/0 cannot be read", read_tile, source, 2, 0, 0)

    def test_part_that_unpacks_to_too_much_is_refused(self) -> None:
        source = open_map(self.save(map_file({(0, 0, 0): bytes(32 * 2**20 + 1)})))
        self.assertRaisesRegex(MapFileError, "tile 0/0/0 cannot be read", read_tile, source, 0, 0, 0)

    def test_tile_request_that_is_not_a_place_gets_a_reason(self) -> None:
        file = self.save(map_file(TILES))
        for asked in ("a/b/c", "2/1", "-1/0/0", "999/0/0", "1" * 5000 + "/0/0"):
            with self.subTest(asked[:20]):
                found = answer(file, f"/town.pmtiles?map-tile={asked}")
                assert found is not None
                self.assertIn("error", json.loads(found[1]))
        found = answer(file, "/town.pmtiles?map-tile=2%2F1%2F3")
        assert found is not None
        self.assertEqual(found[1], b"1/3")

    def test_file_replaced_within_the_same_moment_is_read_again(self) -> None:
        for tiles, credit in ((TILES, "Old"), (TILES | {(2, 0, 0): b"a longer tile"}, "New")):
            source = open_map(self.save(map_file(tiles, attribution=credit)))
            shown = [read_tile(source, 2, x, y) for x, y in ((0, 0), (1, 3))]
            self.assertEqual((source.credit, shown), (credit, [tiles[2, 0, 0], b"1/3"]))

    def test_film_server_answers_with_tiles_and_reasons(self) -> None:
        self.save(map_file(TILES, attribution="Town"))
        touch(self.root / "work/projects/demo/data/motion.json", b"{}")
        base = self.enterContext(serve(self.root, MotionSpec("work/projects/demo/index.html", 1)))
        address = f"{base}/work/assets/maps/town.pmtiles"
        with urlopen(f"{address}?map-tile=2/1/3") as tile:
            self.assertEqual((tile.headers["Content-Type"], tile.read()), ("application/octet-stream", b"1/3"))
        with urlopen(f"{address}?map-tile=9/1/3") as missing:
            self.assertEqual(missing.headers["Content-Type"], "application/json")
            self.assertEqual(json.load(missing), {"error": "town.pmtiles has no tile 9/1/3"})
        with urlopen(f"{address}?map-info") as info:
            self.assertEqual(json.load(info)["credit"], "Town")
        with urlopen(address) as whole:
            self.assertTrue(whole.read().startswith(b"PMTiles"))
        self.assertIsNone(answer(self.root, "/town.pmtiles?version=2"))

    def test_check_names_a_map_file_that_cannot_be_read(self) -> None:
        film = touch(self.root / "work/projects/demo/data/motion.json", b'{"page": "work/projects/demo/index.html"}')
        page = "routeMap(stage, { file: '/work/assets/maps/town.pmtiles' })"
        touch(self.root / "work/projects/demo/index.html", f"<script>{page}</script>".encode())
        self.save(map_file(TILES))
        self.assertEqual(notes(film, self.root), [])
        self.save(b"<html>404")
        self.assertEqual(notes(film, self.root), ["town.pmtiles is not a map in the format PMTiles, version 3"])
