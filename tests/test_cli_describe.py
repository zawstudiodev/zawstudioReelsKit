import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from reelskit.cli.app import main
from reelskit.project import description


class PlanTests(unittest.TestCase):
    def test_pauses_stay_clear_of_speech(self) -> None:
        free = description.pauses([(2, 4), (4.5, 6)], 10)
        self.assertEqual(free, [(0, 1.8), (6.2, 10)])

    def test_long_and_covering_descriptions_are_named(self) -> None:
        free = [(0.0, 2.0)]
        item = description.Description(0.5, "A red door.")
        self.assertIsNone(description.problem(item, 1.0, free))
        self.assertIn("make it shorter", str(description.problem(item, 3.0, free)))
        self.assertIn("cover speech", str(description.problem(description.Description(3, "A dog."), 1.0, free)))
        self.assertIn("words", str(description.problem(description.Description(1.5, "one two three"), None, free)))
        self.assertEqual(description.as_text([description.Description(65, "A dog.")]), "1:05 A dog.\n")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class DescribeTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        self.project = Path("work/projects/demo")
        (self.project / "data").mkdir(parents=True)
        (self.project / "out").mkdir()
        picture = ["-f", "lavfi", "-i", "color=black:s=108x192:d=6:r=30"]
        self.make(*picture, "-f", "lavfi", "-i", "sine=f=220:d=6", "-shortest", self.project / "out" / "demo.mp4")
        self.make("-f", "lavfi", "-i", "sine=f=600:d=1", self.project / "data" / "one.wav")
        items = [{"at": 0.5, "text": "A black screen.", "file": "data/one.wav"}, {"at": 3, "text": "Still black."}]
        (self.project / "data" / "description.json").write_text(json.dumps({"descriptions": items}), "utf-8")

    def make(self, *arguments: str | Path) -> None:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, arguments)], check=True)

    def describe(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["describe", str(self.project), *args])
        return code, out.getvalue() + err.getvalue()

    def test_writes_the_described_film_and_text(self) -> None:
        code, output = self.describe("--no-speech")
        self.assertEqual(code, 0, output)
        self.assertTrue((self.project / "out" / "demo.described.mp4").is_file(), output)
        self.assertIn("Still black.", (self.project / "out" / "demo.described.txt").read_text("utf-8"))

    def test_speech_is_never_covered(self) -> None:
        caption = {"start": 0, "end": 2.5, "text": "Sample words"}
        (self.project / "data" / "captions.json").write_text(json.dumps({"captions": [caption]}), "utf-8")
        code, output = self.describe()
        self.assertEqual(code, 1, output)
        self.assertIn("cover speech", output)
        self.assertFalse((self.project / "out" / "demo.described.mp4").exists())

    def test_unknown_speech_is_not_guessed(self) -> None:
        code, output = self.describe("--propose")
        self.assertNotEqual(code, 0)
        self.assertIn("--no-speech", output)


if __name__ == "__main__":
    unittest.main()
