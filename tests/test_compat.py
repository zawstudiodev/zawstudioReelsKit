import ntpath
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit import compat


class CompatTest(unittest.TestCase):
    def test_batches_are_complete(self) -> None:
        self.assertEqual(list(compat.batched("abcd", 2)), [("a", "b"), ("c", "d")])
        with self.assertRaises(ValueError):
            list(compat.batched("abc", 2))

    def test_a_path_with_a_missing_end_is_resolved_on_every_release(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(os.path, "ALLOW_MISSING", None, create=True):
            root = Path(os.path.realpath(folder))
            self.assertEqual(compat.realpath_allow_missing(root / "no" / "film.mp4"), str(root / "no" / "film.mp4"))
            try:
                (root / "link").symlink_to(root / "nowhere")
            except OSError:
                return
            with self.assertRaises(OSError):
                compat.realpath_allow_missing(root / "link" / "film.mp4")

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
