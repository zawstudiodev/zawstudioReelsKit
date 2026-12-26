import contextlib
import io
import json
import re
import struct
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import blocks
from reelskit.project.scaffold import scaffold

NAMES = ["app-screen", "before-after", "counter", "ending", "list", "price", "quote", "review", "steps", "title"]
OWN_SETTINGS = re.compile(r"\{\s*length: ([\d.]+),(.*?)\}", re.DOTALL)
ROOT_CLASS = re.compile(r"(?<!\d)\.([a-z][a-z-]*)")


class CatalogueTests(unittest.TestCase):
    def test_every_block_has_its_files_and_a_preview(self) -> None:
        self.assertEqual([block.name for block in blocks.catalogue()], NAMES)
        for block in blocks.catalogue():
            with self.subTest(block.name):
                self.assertTrue(all(file.is_file() for file in block.files))
                self.assertEqual(struct.unpack(">2L", block.preview.read_bytes()[16:24]), (270, 480))
                self.assertLess(0, block.picture_at)
                self.assertLess(block.picture_at, block.length)

    def test_catalogue_describes_the_settings_of_the_code(self) -> None:
        for block in blocks.catalogue():
            with self.subTest(block.name):
                code = block.files[1].read_text(encoding="utf-8")
                self.assertIn(f"export function {block.function}(stage, options)", code)
                self.assertIn(f"read('{block.name}', options, ", code)
                found = OWN_SETTINGS.search(code)
                assert found is not None
                names = re.findall(r"(\w+): ", found[2])
                self.assertCountEqual([setting.name for setting in block.settings], names)
                self.assertEqual(block.length, float(found[1]))
                needed = re.findall(r"(\w+): null", found[2])
                samples = {setting.name: setting.sample for setting in block.settings}
                self.assertTrue(all(samples[name] not in ("", None) for name in needed))

    def test_styles_of_the_blocks_do_not_touch_other_scenes(self) -> None:
        for block in blocks.catalogue():
            style = block.files[0].read_text(encoding="utf-8")
            own = tuple(f"{prefix}{block.name}" for prefix in ("", "block-"))
            for line in style.splitlines():
                with self.subTest(block.name, line=line):
                    self.assertTrue(ROOT_CLASS.findall(line)[0].startswith(own))

    def test_unknown_block_gets_the_list_of_names(self) -> None:
        self.assertEqual([block.name for block in blocks.choose(["quote", "list", "quote"])], ["quote", "list"])
        with self.assertRaisesRegex(ValueError, f"^unknown block 'qoute'. Available: {', '.join(NAMES)}$"):
            blocks.choose(["list", "qoute"])

    def test_scenes_follow_each_other(self) -> None:
        before_after, ending = blocks.scenes(blocks.choose(["before-after", "ending"]), 2.5)
        self.assertEqual((before_after.start, before_after.end, ending.start, ending.end), (2.5, 6.5, 6.5, 9.5))
        self.assertEqual(before_after.import_line, "import { beforeAfter } from './blocks/before-after.js';")
        self.assertTrue(ending.code.startswith("ending(stage, {\n  from: 6.5,\n  to: 9.5,\n  text: "))
        self.assertNotIn("logo", ending.code)


class ProjectBlocksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.project = scaffold(Path("work/projects"), "reel")
        self.folder = self.project / "film" / "blocks"

    def reels(self, *arguments: str, code: int = 0) -> tuple[str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(main(["blocks", *arguments]), code, errors.getvalue())
        return output.getvalue(), errors.getvalue()

    def test_block_is_copied_with_the_lines_that_show_it(self) -> None:
        output, errors = self.reels("add", "quote", "ending", str(self.project))
        self.assertEqual(errors, "")
        self.assertIn("[OK] copied to work/projects/reel/film/blocks: base.css, base.js, quote.css, quote.js,", output)
        self.assertCountEqual(
            [file.name for file in self.folder.iterdir()],
            ["base.css", "base.js", "ending.css", "ending.js", "quote.css", "quote.js"],
        )
        self.assertIn(
            "import { quote } from './blocks/quote.js';\nimport { ending } from './blocks/ending.js';", output
        )
        self.assertIn("    quote(stage, {\n      from: 4,\n      to: 8,\n", output)
        self.assertIn("Then the film has 11 s.", output)

    def test_own_version_of_a_file_stays(self) -> None:
        self.reels("add", "quote", str(self.project))
        style, script = self.folder / "quote.css", self.folder / "quote.js"
        style.write_text(".quote-mark { fill: red; }", encoding="utf-8")
        script.write_bytes(script.read_bytes().replace(b"\n", b"\r\n"))
        output, errors = self.reels("add", "quote", str(self.project))
        self.assertIn("copied to work/projects/reel/film/blocks: nothing, it is all there", output)
        self.assertIn("[WARN] work/projects/reel/film/blocks has your own version of quote.css, it stays.", errors)
        self.assertEqual(style.read_text(encoding="utf-8"), ".quote-mark { fill: red; }")

    def test_json_has_the_lines_for_the_film_script(self) -> None:
        data = json.loads(self.reels("add", "price", str(self.project), "--json")[0])
        self.assertEqual([Path(file).name for file in data["files"]], ["base.css", "base.js", "price.css", "price.js"])
        (block,) = data["data"]["blocks"]
        self.assertEqual((block["name"], block["from"], block["to"]), ("price", 4, 8))
        self.assertEqual(block["import"], "import { price } from './blocks/price.js';")
        self.assertIn('oldPrice: "$79"', block["scene"])
        self.assertEqual(data["data"]["duration_s"], 8)

    def test_project_without_a_page_for_the_blocks_gets_no_files(self) -> None:
        page = self.project / "film" / "index.html"
        page.write_text("<main id='stage'></main>", encoding="utf-8")
        self.assertIn(
            "film/index.html has no import map for the blocks", self.reels("add", "list", str(self.project), code=2)[1]
        )
        page.unlink()
        self.assertIn(
            "no such file: work/projects/reel/film/index.html", self.reels("add", "list", str(self.project), code=2)[1]
        )
        (self.project / "data" / "motion.json").unlink()
        message = "ready scenes need a project with an animated film"
        self.assertIn(message, self.reels("add", "list", str(self.project), code=2)[1])
        self.assertFalse(self.folder.exists())

    def test_list_shows_the_blocks_or_the_settings_of_one(self) -> None:
        overview = self.reels("list")[0]
        for name in NAMES:
            self.assertRegex(overview, rf"(?m)^{name} +\d")
        details = self.reels("list", "app-screen")[0]
        self.assertIn(f"Picture: {blocks.SOURCE / 'app-screen' / 'preview.png'}", details)
        self.assertRegex(details, r"(?m)^  tap +where the finger taps, .+ +0\.5, 0\.75$")
        (block,) = json.loads(self.reels("list", "review", "--json")[0])["data"]["blocks"]
        self.assertEqual([setting["name"] for setting in block["settings"]], ["text", "author", "stars", "source"])
        self.assertTrue(Path(block["preview"]).is_file())


if __name__ == "__main__":
    unittest.main()
