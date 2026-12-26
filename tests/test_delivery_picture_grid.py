import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.delivery.picture_grid import save_grid


class PictureGridTests(unittest.TestCase):
    def command(self, *numbers: int, code: int = 0) -> list[str]:
        with tempfile.TemporaryDirectory() as folder, mock.patch("subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], code, b"", b"bad picture")
            save_grid({number: Path(f"{number}.jpg") for number in numbers}, Path(folder) / "a/sheet.jpg")
        command: list[str] = run.call_args.args[0]
        return command

    def test_places_follow_the_number_of_pictures(self) -> None:
        for numbers, layout in (([1], "1x1"), ([1, 2], "2x1"), (range(1, 6), "5x1"), (range(1, 7), "5x2")):
            with self.subTest(numbers=numbers):
                graph = self.command(*numbers)[self.command(*numbers).index("-filter_complex") + 1]
                self.assertTrue(graph.endswith(f"tile={layout}:padding=8"), graph)
                self.assertEqual("concat" in graph, len(numbers) > 1)

    def test_error_of_ffmpeg_is_shown(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "^ffmpeg failed: bad picture$"):
            self.command(1, code=1)


if __name__ == "__main__":
    unittest.main()
