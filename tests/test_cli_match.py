import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.film import color_match
from reelskit.film.clip_look import Correction, Look
from reelskit.film.color_match import Colors, Pictures
from support import cube_file, scene, touch

PROJECT = Path("work/projects/demo")
SEA, SHOP, LUT = "work/assets/video/sea.mp4", "work/assets/video/shop.mp4", "work/assets/luts/warm.cube"
FILM = {"duration_s": 4, "size": [1080, 1920], "background": "#000000", "font": "a.ttf", "scenes": [scene()]}
MOTION = {"page": "film/index.html", "duration": 4}
DARK, LIGHT = Colors((-1.5, -1.5, -1.5), 0.4), Colors((-1.2, -1.2, -1.2), 0.4)


class MatchTests(unittest.TestCase):
    """The pictures are not taken, so the tests run without ffmpeg. Live tests look at them."""

    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        for name in (SEA, SHOP):
            touch(Path(name))
        cube_file(Path(LUT))
        self.write("film.json", FILM)
        self.take = self.enterContext(mock.patch.object(color_match, "take_pictures"))
        self.measure = self.enterContext(mock.patch.object(color_match, "measure", side_effect=[LIGHT, DARK]))
        self.sheet = self.enterContext(mock.patch.object(color_match, "save_sheet"))
        self.enterContext(mock.patch("reelskit.delivery.stills.export", side_effect=lambda _, out: out))

    def write(self, name: str, content: dict[str, Any]) -> Path:
        return touch(PROJECT / "data" / name, json.dumps(content, indent=2).encode())

    def read(self, name: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((PROJECT / "data" / name).read_text(encoding="utf-8"))
        return data

    def match(self, *arguments: str, code: int = 0) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(output):
            self.assertEqual(main(["match", str(PROJECT), *arguments]), code, output.getvalue())
        return output.getvalue() if "--json" in arguments else output.getvalue().replace("\\", "/")

    def looks(self) -> list[Look]:
        """Return the look of every column of the picture."""
        columns: list[Pictures] = self.sheet.call_args.args[0]
        return [column.look for column in columns]

    def test_correction_is_shown_and_saved_in_both_kinds_of_film(self) -> None:
        for name, content in (("film.json", FILM), ("motion.json", MOTION)):
            self.write(name, content)
            self.measure.side_effect = [LIGHT, DARK]
            with self.subTest(name):
                self.assertEqual(
                    self.match(SEA, "--to", SHOP).splitlines(),
                    [
                        f"{SEA}: exposure +0.95 stops, contrast 1, red 1, blue 1",
                        "[OK] saved the comparison: work/projects/demo/out/match.png",
                        f"from left to right: {SEA} as it is, {SEA} with its correction, {SHOP} as it is",
                        f"[OK] correction saved in work/projects/demo/data/{name}, the old file is "
                        f"{name.replace('.json', '.backup-1.json')}",
                    ],
                )
                correction = {"file": SEA, "exposure": 0.95, "contrast": 1, "red": 1, "blue": 1}
                self.assertEqual(self.read(name), content | {"corrections": [correction]})
                self.assertEqual(self.read(name.replace(".json", ".backup-1.json")), content)
                self.assertEqual(self.looks(), [Look(), Look(Correction(SEA, 0.95)), Look()])

    def test_earlier_correction_of_the_same_clip_is_replaced(self) -> None:
        old = {"file": f"{PROJECT.as_posix()}/../../assets/video/sea.mp4", "exposure": 2}
        other = {"file": SHOP, "exposure": -1, "contrast": 1, "red": 1, "blue": 1}
        self.write("film.json", FILM | {"corrections": [old, other], "lut": LUT})
        output = self.match(SEA, "--to", SHOP)
        self.assertEqual([item["file"] for item in self.read("film.json")["corrections"]], [SHOP, SEA])
        self.assertIn(
            f"{SEA} as it is, {SEA} with its correction and warm.cube, {SHOP} with its correction and", output
        )
        clip, target = (call.args[0].look for call in reversed(self.measure.call_args_list))
        self.assertEqual((clip, target), (Look(), Look(Correction(SHOP, -1))))

    def test_strong_difference_is_named(self) -> None:
        self.measure.side_effect = [LIGHT, Colors((-3, -3, -1), 0.1)]
        output = self.match(SEA, "--to", SHOP)
        self.assertIn(
            "[WARN] the clips differ too much for a simple correction, which stops at the limit of contrast, exposure, "
            "blue",
            output,
        )

    def test_lut_alone_is_only_shown(self) -> None:
        output = self.match(SEA, "--lut", LUT, "--out", "look.png")
        self.assertIn(f"from left to right: {SEA} as it is, {SEA} with warm.cube\n", output)
        self.assertIn(
            f'To use the LUT in the film, write "lut": "{LUT}" into work/projects/demo/data/film.json', output
        )
        self.assertEqual(self.read("film.json"), FILM)
        self.assertEqual(self.looks(), [Look(), Look(lut=Path.cwd() / LUT)])
        self.measure.assert_not_called()
        self.write("film.json", FILM | {"lut": LUT})
        self.assertNotIn("To use the LUT", self.match(SEA, "--lut", LUT))

    def test_json_has_the_correction(self) -> None:
        answer = json.loads(self.match(SEA, "--to", SHOP, "--json"))
        self.assertEqual(answer["data"]["correction"], self.read("film.json")["corrections"][0])
        self.assertIn("film.backup-1.json", "".join(answer["files"]))
        self.measure.side_effect = [LIGHT, Colors((-3, -3, -1), 0.1)]
        output = self.match(SEA, "--to", SHOP, "--lut", LUT, "--json")
        codes = [message["code"] for message in json.loads(output)["messages"]]
        self.assertEqual(codes, ["match.limit", "file.saved", "match.columns", "match.saved", "match.use_lut"])

    def test_wrong_requests_change_nothing(self) -> None:
        touch(Path("one.cube"), b"LUT_1D_SIZE 2")
        for arguments, message in (
            ([SEA], "name another clip with --to or a LUT with --lut"),
            (["none.mp4", "--to", SHOP], "no such file: none.mp4"),
            ([SEA, "--to", "none.mp4"], "no such file: none.mp4"),
            ([SEA, "--lut", "none.cube"], "no such file: none.cube"),
            ([SEA, "--lut", "one.cube"], "cannot use the LUT one.cube: a 1D table"),
            ([SEA, "--to", SHOP, "--out", "match.gif"], "cannot save a cover as 'match.gif'"),
        ):
            with self.subTest(arguments):
                self.assertIn(message, self.match(*arguments, code=2))
        self.write("film.json", {"duration_s": 4, "composition": "film/index.html"})
        self.assertIn("film.json cannot change their colors", self.match(SEA, "--to", SHOP, code=2))
        self.assertFalse(list((PROJECT / "data").glob("*backup*")))


if __name__ == "__main__":
    unittest.main()
