import contextlib
import io
import json
import os
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path

import support
from reelskit.cli.app import build_parser, main
from reelskit.film import spec as film
from reelskit.motion import spec as motion
from reelskit.project import language, params
from reelskit.schema import SpecError


class LanguageTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        self.data = Path("work/projects/demo/data")
        self.data.mkdir(parents=True)
        self.write("texts.en.json", {"head": "Hello for {price}", "end": "Bye"})
        self.write("texts.pl.json", {"head": "Cześć za {price}", "end": "Pa"})
        page = {"page": "film/index.html", "duration": 4, "params": {"price": {"type": "integer", "default": 5}}}
        self.write("motion.json", page)

    def write(self, name: str, content: object) -> None:
        (self.data / name).write_text(json.dumps(content, ensure_ascii=False), "utf-8")

    def page(self) -> Mapping[str, params.Value]:
        return motion.load_spec(self.data / "motion.json").params

    def test_a_language_fills_the_texts(self) -> None:
        with language.chosen("en"):
            self.assertEqual(self.page()["head"], "Hello for 5")
        with language.chosen("pl", "en"):
            self.assertEqual(self.page()["end"], "Pa\nBye")
        with self.assertRaisesRegex(SpecError, "--language"):
            self.page()
        self.write("reel.json", {"language": "pl"})
        self.assertEqual(self.page()["end"], "Pa")

    def test_a_missing_translation_is_named(self) -> None:
        self.write("texts.de.json", {"head": "Hallo"})
        self.assertEqual(language.missing(self.data, "de"), ["texts.de.json: missing translation 'end'"])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["check", "work/projects/demo", "--language", "all"])
        output = out.getvalue() + err.getvalue()
        self.assertEqual(code, 1, output)
        self.assertRegex(output, r"\[FAIL\].*missing translation 'end'")

    def text_film(self) -> None:
        (self.data / "motion.json").unlink()
        support.touch(Path(support.FONT), support.tiny_font("ABehloy", [600] * 8))
        for code, head in (("en", "Hello"), ("pl", "A" * 60)):
            self.write(f"texts.{code}.json", {"head": head})
            self.write(f"captions.{code}.json", {"captions": []})
        data = {
            "duration_s": 5,
            "size": [1080, 1920],
            "background": "#000000",
            "font": support.FONT,
            "captions": {"file": (self.data / "captions.json").as_posix()},
            "scenes": [support.scene(text="{head}", size=120, y=800)],
        }
        self.write("film.json", data)
        reel = {"slug": "demo", "format": "reel", "resolution": [1080, 1920], "fps": 30, "duration_s": 5}
        self.write("reel.json", reel | {"elements": []})

    def test_a_text_film_takes_the_scene_texts_and_captions_of_the_language(self) -> None:
        self.text_film()
        with language.chosen("en"):
            spec = film.load_spec(self.data / "film.json")
        self.assertEqual(spec.scenes[0].text, "Hello")
        assert spec.captions is not None
        self.assertTrue(spec.captions.file.endswith("captions.en.json"))

    def test_the_width_of_the_text_is_checked_in_every_language(self) -> None:
        self.text_film()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            main(["check", "work/projects/demo", "--language", "all"])
        output = out.getvalue() + err.getvalue()
        self.assertRegex(output, r"\[FAIL\] pl: film\.json: scene 1: right edge")
        self.assertNotRegex(output, r"en: film\.json: scene 1: right edge")

    def test_render_accepts_the_options(self) -> None:
        args = build_parser().parse_args(["render", "demo", "--language", "en", "--second-language", "pl"])
        self.assertEqual((args.language, args.second_language), ("en", "pl"))


if __name__ == "__main__":
    unittest.main()
