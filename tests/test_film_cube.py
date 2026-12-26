import os
import tempfile
import unittest
from itertools import product
from pathlib import Path

from reelskit.film.cube import EXPORT, Cube, read_cube
from support import cube_file, touch

CORNERS = tuple(f"{red} {green} {blue}" for blue, green, red in product((0, 1), repeat=3))


class CubeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "ciepły film.cube"

    def reason(self, *lines: str) -> str:
        touch(self.file, "\n".join(lines).encode())
        with self.assertRaises(ValueError) as error:
            read_cube(self.file)
        text = str(error.exception)
        self.assertTrue(text.startswith("cannot use the LUT ciepły film.cube: "), text)
        self.assertTrue(text.endswith(f". {EXPORT}"), text)
        return text.removeprefix("cannot use the LUT ciepły film.cube: ").removesuffix(f". {EXPORT}")

    def test_table_is_read_with_everything_that_programs_write_around_it(self) -> None:
        around = ["# made by a program", 'TITLE "Warm 1 2 3"', "", "LUT_3D_SIZE 2"]
        around += ["DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1 1 1.000000", "LUT_3D_INPUT_RANGE 0.0 1.0", ""]
        for start, ending in ("", "\n"), ("\ufeff", "\r\n"):
            with self.subTest(ending=ending):
                touch(self.file, (start + ending.join([*around, *CORNERS])).encode())
                self.assertEqual(read_cube(self.file), Cube(2, CORNERS))

    def test_colors_outside_the_range_and_with_an_exponent_are_kept(self) -> None:
        rows = ("-0.02 0 0", "1.2 0 0", "1e-05 1.0E+0 0", *CORNERS[3:])
        touch(self.file, "\n".join(["LUT_3D_SIZE 2", *rows]).encode())
        self.assertEqual(read_cube(self.file).rows, rows)

    def test_clean_copy_is_the_same_table(self) -> None:
        copy = self.file.with_name("copy.cube")
        Cube(2, CORNERS).save(copy)
        self.assertEqual(copy.read_bytes().split(), " ".join(["LUT_3D_SIZE 2", *CORNERS]).encode().split())
        self.assertEqual(read_cube(copy), Cube(2, CORNERS))

    def test_file_that_ffmpeg_would_read_wrong_is_explained(self) -> None:
        size = "LUT_3D_SIZE 2"
        for lines, reason in (
            ([], "it has no LUT_3D_SIZE"),
            (CORNERS, "it has no LUT_3D_SIZE"),
            ([size, *CORNERS[1:]], "it has 7 colors, but a LUT of the size 2 needs 8"),
            ([size, *CORNERS, "0 0 0"], "it has 9 colors, but a LUT of the size 2 needs 8"),
            (["LUT_3D_SIZE 257"], "LUT_3D_SIZE must be from 2 to 256"),
            (["LUT_3D_SIZE 1"], "LUT_3D_SIZE must be from 2 to 256"),
            (["LUT_3D_SIZE"], "LUT_3D_SIZE must be from 2 to 256"),
            (["LUT_3D_SIZE two"], "LUT_3D_SIZE must be from 2 to 256"),
            (["LUT_1D_SIZE 2", "0 0 0", "1 1 1"], "a 1D table (LUT_1D_SIZE) is not supported"),
            ([size, "DOMAIN_MAX 2 2 2", *CORNERS], "line 2 asks for colors outside 0 to 1: DOMAIN_MAX 2 2 2"),
            ([size, "DOMAIN_MIN 0.1 0 0"], "line 2 asks for colors outside 0 to 1: DOMAIN_MIN 0.1 0 0"),
            ([size, "LUT_3D_INPUT_RANGE 0 4"], "line 2 asks for colors outside 0 to 1: LUT_3D_INPUT_RANGE 0 4"),
            ([size, "nan 0 0"], "line 2 is unknown: nan 0 0"),
            ([size, "0 inf 0"], "line 2 is unknown: 0 inf 0"),
            ([size, "0 0"], "line 2 is unknown: 0 0"),
            (["\x00\x01binary" * 9], f"line 1 is unknown: {('\x00\x01binary' * 9)[:40]}"),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(self.reason(*lines), reason)

    def test_changed_file_is_read_again(self) -> None:
        cube_file(self.file)
        first = read_cube(self.file)
        self.assertIs(read_cube(self.file), first)
        cube_file(self.file, lambda red, green, blue: (green, blue, red))
        os.utime(self.file, ns=(0, self.file.stat().st_mtime_ns + 10**9))
        self.assertNotEqual(read_cube(self.file), first)


if __name__ == "__main__":
    unittest.main()
