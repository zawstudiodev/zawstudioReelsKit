import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from reelskit.motion import split


class SplitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def part(self, number: int, **changes: object) -> split.Description:
        file = self.folder / f"{split.stem(number, 3)}.mp4"
        file.write_bytes(b"video %d" % number)
        frames = split.part_frames(100, number, 3)
        description = split.Description(
            "demo",
            number,
            3,
            frames.start,
            len(frames),
            100,
            "abc",
            "140.0",
            30,
            "1080p",
            "standard",
            "9:16",
            "h264",
            file.name,
            split.digest(file),
        )
        description = replace(description, **changes)  # type: ignore[arg-type]
        split.save(self.folder, description)
        return description

    def test_parts_cover_the_film_on_segment_borders(self) -> None:
        parts = [split.part_frames(100, number, 3) for number in (1, 2, 3)]
        self.assertEqual(parts, [range(0, 24), range(24, 72), range(72, 100)])
        with self.assertRaisesRegex(ValueError, "too short"):
            split.part_frames(100, 1, 6)
        with self.assertRaisesRegex(ValueError, "2/5"):
            split.parse_part("6/5")

    def test_missing_part_is_named(self) -> None:
        self.part(1)
        self.part(3)
        with self.assertRaisesRegex(ValueError, "missing parts: 2/3"):
            split.collect(self.folder)

    def test_other_version_browser_or_damaged_file_is_refused(self) -> None:
        self.part(1)
        self.part(2)
        self.part(3, state="other")
        with self.assertRaisesRegex(ValueError, "differ in state"):
            split.collect(self.folder)
        self.part(3, browser="141.0")
        with self.assertRaisesRegex(ValueError, "different browser versions"):
            split.collect(self.folder)
        self.assertEqual(len(split.collect(self.folder, any_browser=True)), 3)
        (self.folder / "part-2-of-3.mp4").write_bytes(b"cut")
        with self.assertRaisesRegex(ValueError, "damaged"):
            split.collect(self.folder, any_browser=True)
