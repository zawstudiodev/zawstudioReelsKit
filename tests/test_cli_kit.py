import contextlib
import io
import json
import socket
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from reelskit.cli.app import main


class KitTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = self.root / "work" / "projects" / "bread"
        data = self.project / "data"
        data.mkdir(parents=True)
        film = {
            "duration_s": 2,
            "size": [1080, 1920],
            "background": "#000000",
            "font": "font.ttf",
            "scenes": [{"start": 0, "end": 2, "text": "Bread"}],
        }
        (data / "film.json").write_text(json.dumps(film), encoding="utf-8")
        captions = {"captions": [{"start": 0, "end": 1, "text": "Bread"}]}
        (data / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
        (data / "reel.json").write_text("{}", encoding="utf-8")
        (self.root / "font.ttf").write_bytes(b"font")
        self.enterContext(contextlib.chdir(self.root))

    def run_kit(self) -> tuple[int, str]:
        output = io.StringIO()
        with (
            unittest.mock.patch.object(socket.socket, "connect", side_effect=AssertionError("network")),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            code = main(["kit", "work/projects/bread", "--own", "--platform", "instagram,youtube"])
        return code, output.getvalue()

    def test_every_missing_part_is_a_line_of_the_checklist(self) -> None:
        code, _ = self.run_kit()
        self.assertEqual(code, 0)
        checklist = (self.project / "out" / "kit" / "checklist.md").read_text(encoding="utf-8")
        for part in ("no film", "no cover", "no post text for instagram", "no alternative text"):
            self.assertIn(f"- [ ] {part}", checklist)
        for check in ("Music rights", "AI label", "Spelling", "Date", "Title"):
            self.assertIn(f"- [ ] {check}", checklist)

    def test_complete_folder_and_leftover_files(self) -> None:
        out = self.project / "out"
        out.mkdir()
        (out / "bread.mp4").write_bytes(b"film")
        (out / "cover.png").write_bytes(b"cover")
        (self.project / "publish.md").write_text("Fresh bread today. #bread", encoding="utf-8")
        (self.project / "alt.md").write_text("A loaf of bread.", encoding="utf-8")
        (out / "kit").mkdir()
        (out / "kit" / "old.txt").write_text("old", encoding="utf-8")
        with unittest.mock.patch("reelskit.cli.kit.film_length", return_value=None):
            _, output = self.run_kit()
        files = {file.name for file in (out / "kit").iterdir()}
        expected = {"bread.mp4", "cover.png", "captions.srt", "publish.md", "alt-text.md", "credits.txt"}
        self.assertLessEqual(expected | {"checklist.md"}, files)
        self.assertIn("old.txt in the folder is from an earlier run", output)


if __name__ == "__main__":
    unittest.main()
