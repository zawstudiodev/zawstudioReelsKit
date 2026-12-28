from __future__ import annotations

import unittest

from support import load_script


class BuildPageTest(unittest.TestCase):
    def test_only_the_canvas_way_puts_the_stage_in_a_canvas(self) -> None:
        bench = load_script("capture_bench")
        self.assertNotIn("<canvas", bench.build_page(canvas=False))
        self.assertIn("<canvas", bench.build_page(canvas=True))
        for canvas in (False, True):
            self.assertIn("window.seek", bench.build_page(canvas=canvas))
