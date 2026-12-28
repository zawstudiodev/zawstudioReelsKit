import ntpath
import sys
import unittest

from reelskit import compat


class CompatTest(unittest.TestCase):
    def test_batches_are_complete(self) -> None:
        self.assertEqual(list(compat.batched("abcd", 2)), [("a", "b"), ("c", "d")])
        with self.assertRaises(ValueError):
            list(compat.batched("abc", 2))

    def test_names_that_windows_refuses(self) -> None:
        for name in ("CON", "nul.mp4", "com1 .txt", "ab:c", "a?", "end.", "end ", "folder/LPT9/film.mp4"):
            self.assertTrue(compat.is_reserved_path(name), name)
        for name in ("film.mp4", "console", "COM10", ".", "..", "C:\\films\\one.mp4", "a/b"):
            self.assertFalse(compat.is_reserved_path(name), name)

    @unittest.skipIf(sys.version_info < (3, 13), "ntpath.isreserved is new in Python 3.13")
    def test_the_same_answers_as_the_standard_library(self) -> None:
        if sys.version_info < (3, 13):
            return
        for name in (
            "CON",
            "nul.mp4",
            "a:b",
            "ab:c",
            "end.",
            "film.mp4",
            "COM10",
            "x/AUX",
            "\x01",
            "C:\\a\\b",
            "con.a.b",
        ):
            self.assertEqual(compat.is_reserved_path(name), ntpath.isreserved(name), name)
