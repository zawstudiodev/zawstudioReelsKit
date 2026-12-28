import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.cli.qr import ending_scene
from reelskit.delivery import qr
from reelskit.film.spec import FilmSpec
from reelskit.standards import ENDING_QR_WIDTH, QR_MIN_MODULE_PX

ADDRESS = "https://example.com/offer"


def run(*words: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(words))
    return code, out.getvalue()


class QrTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(self.folder))

    def test_png_and_svg_hold_the_quiet_margin(self) -> None:
        side = qr.modules(ADDRESS)
        content = qr.png(qr.matrix(ADDRESS), side * 3)
        self.assertEqual(int.from_bytes(content[16:20]), side * 3)
        self.assertIn(f'viewBox="0 0 {side} {side}"', qr.svg(qr.matrix(ADDRESS), 500))
        self.assertEqual(run("qr", ADDRESS, "--out", "code.svg")[0], 0)
        self.assertTrue(Path("code.svg").is_file())

    def test_places_of_the_ending_code_are_large_enough(self) -> None:
        self.assertGreaterEqual(ENDING_QR_WIDTH / qr.modules("x" * 53), QR_MIN_MODULE_PX)

    def test_ending_scene_is_a_valid_text_film(self) -> None:
        scene = ending_scene(0, "See the offer", ADDRESS, "qr.png", "logo.png")
        data = {"duration_s": 4, "size": [1080, 1920], "background": "#000000", "font": "f.ttf", "scenes": [scene]}
        with mock.patch("reelskit.film.spec.FilmSpec.fitted", lambda spec, platform: spec):
            self.assertEqual(len(FilmSpec.from_dict(data).scenes[0].images), 2)

    def test_ending_prints_a_block_for_an_animated_film(self) -> None:
        Path("p/data").mkdir(parents=True)
        Path(".git").mkdir()
        code, text = run("qr", ADDRESS, "--ending", "p", "--sentence", "See it")
        self.assertEqual(code, 0, text)
        self.assertIn('"qr": "/p/assets/qr.png"', text)
        self.assertEqual(json.loads(text[text.index("{") : text.rindex("}") + 1])["action"], ADDRESS)

    def test_read_back_without_a_reader_says_so(self) -> None:
        with mock.patch.dict(os.environ, {"PATH": ""}):
            code, text = run("qr", ADDRESS, "--read-back", "frame.png")
        self.assertEqual(code, 2)
        self.assertIn("zbarimg", text)


if __name__ == "__main__":
    unittest.main()
