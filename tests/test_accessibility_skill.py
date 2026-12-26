import contextlib
import io
import json
import re
import unittest
from typing import ClassVar
from unittest import mock

from reelskit import standards
from support import ROOT

SKILL = (ROOT / ".agents/skills/reel-accessibility-review/SKILL.md").read_text(encoding="utf-8")
REPORT = (ROOT / "docs/accessibility-review.md").read_text(encoding="utf-8")
FILM = ROOT / "examples/text-film/data"


def contrast(first: str, second: str) -> float:
    """Run the command that the skill gives to the reader."""
    found = re.search(r'^python -c "(.+)" F3EAD7 14120F$', SKILL, re.MULTILINE)
    if found is None:
        raise AssertionError("the skill has no command for the contrast")
    printed = io.StringIO()
    with mock.patch("sys.argv", ["-c", first, second]), contextlib.redirect_stdout(printed):
        exec(found[1], {})
    return float(printed.getvalue())


class AccessibilityReviewTests(unittest.TestCase):
    rows: ClassVar[list[str]] = re.findall(r"^\| (?!Point|Question).+\|$", SKILL, re.MULTILINE)

    def row(self, start: str) -> str:
        return next(row for row in self.rows if row.startswith(f"| {start}"))

    def test_every_point_has_a_source(self) -> None:
        self.assertGreaterEqual(len(self.rows), 13)
        targets = dict(re.findall(r"^\[([a-z-]+)\]: (https://\S+)$", SKILL, re.MULTILINE))
        for row in self.rows:
            with self.subTest(row[:40]):
                source = row.rstrip(" |").rsplit("|", 1)[1]
                names = re.findall(r"\]\[([a-z-]+)\]", source)
                self.assertTrue(names or "](../" in source or "WCAG has no" in source, source)
                self.assertLessEqual(set(names), set(targets))

    def test_limits_are_the_ones_of_the_kit(self) -> None:
        background = standards.MUSIC_BELOW_VOICE_DB + 18
        for start, text in (
            ("Flashing", f"at most {standards.MAX_FLASHES_PER_S} flashes in one second"),
            ("Reading", f"at most {standards.READING_SPEED_CPS} characters per second"),
            ("Reading", f"{standards.POLISH_READING_SPEED_CPS} in Polish"),
            ("Place", f"between x {standards.SAFE_MARGIN} and {standards.LAYOUT_SIZE[0] - standards.SAFE_MARGIN}"),
            ("Voice", f"at least {standards.MIN_VOICE_OVER_MUSIC_DB:.0f} dB louder, better {background:.0f} dB"),
        ):
            with self.subTest(text):
                self.assertIn(text, self.row(start))

    def test_contrast_follows_the_formula_and_never_rounds_up(self) -> None:
        self.assertEqual(contrast("000000", "FFFFFF"), 21)
        self.assertEqual(contrast("FFFFFF", "777777"), 4.47)
        self.assertEqual(contrast("FFFFFF", "767676"), 4.54)

    def test_skill_and_report_promise_no_conformance(self) -> None:
        self.assertIn("it never proves that a film meets a law or a standard", SKILL)
        self.assertIn("they do not say that a film meets a law or conforms to WCAG", REPORT)
        self.assertNotRegex(REPORT, r"(?i)\b(is|are) (fully )?(accessible|compliant)\b")

    def test_quality_review_points_to_the_skill(self) -> None:
        text = (ROOT / ".agents/skills/reel-quality-review/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("`reel-accessibility-review`", text)

    def test_report_holds_the_reading_times_of_the_text_film(self) -> None:
        scenes = json.loads((FILM / "film.json").read_text(encoding="utf-8"))["scenes"]
        captions = json.loads((FILM / "captions.json").read_text(encoding="utf-8"))["captions"]
        speeds = []
        for scene in scenes:
            texts = [scene["text"]]
            texts += [each["text"] for each in captions if scene["start"] <= each["start"] < scene["end"]]
            speeds.append(f"{sum(map(len, texts)) / (scene['end'] - scene['start']):.1f}")
        self.assertIn(f"{', '.join(speeds[:-1])} and {speeds[-1]} characters per second", REPORT)

    def test_report_holds_the_contrast_of_the_text_film(self) -> None:
        for scene in json.loads((FILM / "film.json").read_text(encoding="utf-8"))["scenes"]:
            box = scene["boxes"][0]
            behind = box["color"] if box["h"] == standards.LAYOUT_SIZE[1] else "#14120F"
            with self.subTest(scene["text"]):
                self.assertIn(f"{contrast(scene['color'][1:], behind[1:])}:1", REPORT)


if __name__ == "__main__":
    unittest.main()
