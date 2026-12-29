import re
import unittest

from reelskit.delivery.profiles import PLATFORMS
from reelskit.motion.access import RUNTIME
from reelskit.standards import SAFE_MARGIN


class LayoutNumberTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = (RUNTIME / "layout.js").read_text(encoding="utf-8")

    def test_layouts_keep_the_covered_zones_of_the_platforms(self) -> None:
        zones = PLATFORMS["all"].zones
        expected = f"{{ top: {zones.top}, bottom: {zones.bottom}, left: {zones.left}, right: {zones.right} }}"
        self.assertIn(f"const COVERED = {expected};", self.script)

    def test_text_keeps_the_safe_margin(self) -> None:
        self.assertEqual(re.findall(r"const MARGIN = (\d+);", self.script), [str(SAFE_MARGIN)])
