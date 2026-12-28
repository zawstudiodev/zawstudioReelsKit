import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.delivery.runner import run_ffmpeg


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is not installed")
class CompareCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / "demo"
        self.film = self.project / "out" / "demo.mp4"
        self.film.parent.mkdir(parents=True)
        self.draw("black")

    def draw(self, color: str) -> None:
        run_ffmpeg("-f", "lavfi", "-i", f"color=c={color}:s=64x64:d=1:r=10", "-c:v", "libx264", self.film)

    def run_compare(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["compare", str(self.project), *arguments])
        return code, output.getvalue()

    def test_a_project_is_checked_against_its_reference(self) -> None:
        self.assertEqual(self.run_compare()[0], 2)
        self.assertEqual(self.run_compare("--save-reference")[0], 0)
        code, output = self.run_compare()
        self.assertEqual(code, 0, output)
        self.assertIn("no difference", output)
        self.draw("white")
        code, output = self.run_compare()
        self.assertEqual(code, 1)
        self.assertIn("the picture differs from 0:00.000 to 0:01.000", output)
        self.assertTrue(self.film.with_name("demo.compare.png").is_file())


if __name__ == "__main__":
    unittest.main()
