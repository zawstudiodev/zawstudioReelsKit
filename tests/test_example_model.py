"""The model of the 3D example is what its script writes."""

from __future__ import annotations

import runpy
import unittest

from support import ROOT


class ExampleModelTests(unittest.TestCase):
    def test_the_model_file_comes_from_the_script(self) -> None:
        folder = ROOT / "examples" / "three-film"
        build = runpy.run_path(str(folder / "make_model.py"))["build"]
        self.assertEqual((folder.parent / "assets" / "models" / "bottle.glb").read_bytes(), build())
