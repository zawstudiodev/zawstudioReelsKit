import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.delivery.profiles import QUALITIES
from reelskit.delivery.timing import Span
from reelskit.film import light_copy
from reelskit.film.light_copy import CACHE, Used, is_preview, light_copies
from support import touch


class PreviewTests(unittest.TestCase):
    def test_final_film_is_whole_and_has_at_least_the_standard_quality(self) -> None:
        part = Span(0, 30, 30)
        found = {(name, span is None): is_preview(QUALITIES[name], span) for name in QUALITIES for span in (None, part)}
        self.assertEqual([key for key, is_one in found.items() if not is_one], [("standard", True), ("master", True)])


class WindowTests(unittest.TestCase):
    def test_copy_has_whole_steps_around_the_used_part(self) -> None:
        for first, last, expected in (
            (0, 4, (0, 10)),
            (3, 9.5, (0, 20)),
            (10.5, 14, (0, 20)),
            (11, 19, (10, 20)),
            (600, 603, (590, 610)),
        ):
            with self.subTest(first=first, last=last):
                self.assertEqual(Used(Path("a.mp4"), 2160, 0, first, last).window, expected)


class CopyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.clip = touch(self.root / "clip.mp4", b"first")
        self.commands: list[list[str]] = []

    def run_ffmpeg(self, arguments: list[str], _: Path) -> None:
        self.commands.append(arguments)
        touch(Path(arguments[-1]))

    def used(self, first: float = 0, last: float = 4, lines: int = 2160, start: float = 0) -> Used:
        return Used(self.clip, lines, start, first, last)

    def copies(self, *used: Used) -> dict[Used, Path]:
        return light_copies(used, self.root, self.run_ffmpeg)

    def saved(self) -> list[str]:
        """Return the seconds in the names of all copies."""
        return sorted(file.stem.partition("-")[2] for file in (self.root / CACHE).glob("*.mkv"))

    def test_light_clip_is_read_itself(self) -> None:
        self.assertEqual(self.copies(self.used(lines=1080), self.used(lines=720)), {})
        self.assertEqual((self.commands, (self.root / CACHE).exists()), ([], False))
        self.assertEqual(len(self.copies(self.used(lines=1081))), 1)

    def test_copy_is_made_once_for_all_parts_that_it_covers(self) -> None:
        long, short = self.used(1, 19), self.used(12, 13)
        (copy,) = self.copies(long).values()
        self.assertTrue(copy.is_file())
        self.assertEqual(copy.parent, self.root / CACHE)
        self.assertEqual(self.copies(short, long), {short: copy, long: copy})
        self.assertEqual((len(self.commands), self.saved()), (1, ["0-20"]))

    def test_scenes_that_follow_each_other_share_a_copy(self) -> None:
        scenes = [self.used(second, second + 4) for second in (0, 4, 8, 12, 60)]
        self.assertEqual(len(self.copies(*scenes)), 5)
        self.assertEqual(self.saved(), ["0-20", "50-70"])
        self.copies(*scenes, self.used(25, 27))
        self.assertEqual(self.saved(), ["0-20", "20-30", "50-70"])

    def test_copy_belongs_to_the_content_of_the_clip(self) -> None:
        (first,) = self.copies(self.used()).values()
        self.clip = touch(self.root / "renamed.mp4", b"first")
        self.assertEqual(list(self.copies(self.used()).values()), [first])
        self.clip = touch(self.root / "clip.mp4", b"other")
        os.utime(self.clip, (1, 1))
        self.assertNotIn(first, self.copies(self.used()).values())
        self.assertEqual(len(self.commands), 2)

    def test_checksum_is_counted_again_only_for_a_changed_file(self) -> None:
        with mock.patch.object(light_copy, "sha256_file", return_value="0a1b") as count:
            self.copies(self.used())
            self.copies(self.used())
            self.assertEqual(count.call_count, 1)
            os.utime(self.clip, (1, 1))
            self.copies(self.used())
        self.assertEqual((count.call_count, len(self.commands)), (2, 1))

    def test_copy_that_cannot_be_made_does_not_stop_the_preview(self) -> None:
        for problem in (RuntimeError("ffmpeg failed"), PermissionError(13, "read-only")):
            with self.subTest(problem=problem):
                run = mock.Mock(side_effect=problem)
                self.assertEqual(light_copies([self.used()], self.root, run), {})
                run.assert_called_once()
        self.assertEqual(self.saved(), [])
        self.clip.unlink()
        self.assertEqual(self.copies(self.used()), {})

    def test_other_clips_get_their_copy_when_one_fails(self) -> None:
        damaged, good = self.used(), Used(touch(self.root / "good.mp4", b"good"), 2160, 0, 0, 4)

        def run(arguments: list[str], folder: Path) -> None:
            if str(self.clip) in arguments:
                raise RuntimeError
            self.run_ffmpeg(arguments, folder)

        self.assertEqual(list(light_copies([damaged, good], self.root, run)), [good])

    def test_stop_by_the_user_leaves_no_copy(self) -> None:
        run = mock.Mock(side_effect=KeyboardInterrupt)
        self.assertRaises(KeyboardInterrupt, light_copies, [self.used()], self.root, run)
        self.assertEqual(self.saved(), [])

    def test_copy_keeps_the_time_stamps_of_the_file(self) -> None:
        self.copies(self.used(start=1.4), self.used(31, 39, start=1.4))
        early, late = self.commands
        self.assertNotIn("-ss", early)
        self.assertEqual(late[late.index("-ss") + 1], "31.400000")
        self.assertLess(late.index("-seek_timestamp"), late.index("-i"))
        for command, end in ((early, "11.400000"), (late, "41.400000")):
            self.assertIn("-copyts", command)
            self.assertTrue(command[command.index("-vf") + 1].startswith(f"trim=end={end},scale="))
            self.assertEqual(command[command.index("-fps_mode") + 1], "passthrough")


if __name__ == "__main__":
    unittest.main()
