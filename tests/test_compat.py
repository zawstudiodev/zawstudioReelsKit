import os
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit import compat


class CompatTest(unittest.TestCase):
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
