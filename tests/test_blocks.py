import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import blocks

NAMES = ("title", "list", "quote", "before-after", "price", "counter", "app-screen", "review", "steps", "ending")


class CatalogueTests(unittest.TestCase):
    def test_ten_blocks_with_their_files_and_settings(self) -> None:
        found = blocks.catalogue()
        self.assertEqual(tuple(block.name for block in found), NAMES)
        for block in found:
            with self.subTest(block.name):
                source = block.source.read_text(encoding="utf-8")
                self.assertIn(f"export function {block.function}(", source)
                self.assertTrue(block.preview.read_bytes().startswith(b"\x89PNG"))
                for setting in block.settings:
                    self.assertRegex(source, rf"\b{setting}\b")


class AddTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.project / "film").mkdir()

    def test_copies_the_block_and_its_shared_file_once(self) -> None:
        written = blocks.add(blocks.find("title"), self.project)
        self.assertEqual(sorted(path.name for path in written), ["base.js", "title.js"])
        self.assertEqual(blocks.add(blocks.find("title"), self.project), [])

    def test_changed_copy_stays_until_replace(self) -> None:
        block = blocks.find("title")
        blocks.add(block, self.project)
        copy = self.project / "film/blocks/title.js"
        copy.write_text("mine", encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "--replace"):
            blocks.add(block, self.project)
        self.assertEqual(copy.read_text(encoding="utf-8"), "mine")
        blocks.add(block, self.project, replace=True)
        self.assertEqual(copy.read_bytes(), block.source.read_bytes())

    def test_changed_shared_file_is_kept(self) -> None:
        blocks.add(blocks.find("title"), self.project)
        shared = self.project / "film/blocks/base.js"
        shared.write_text("mine", encoding="utf-8")
        blocks.add(blocks.find("list"), self.project)
        self.assertEqual(shared.read_text(encoding="utf-8"), "mine")

    def test_unknown_block_and_project_without_film(self) -> None:
        with self.assertRaisesRegex(ValueError, "there is no block 'nothing'"):
            blocks.find("nothing")
        with self.assertRaisesRegex(FileNotFoundError, "no film folder"):
            blocks.add(blocks.find("title"), self.project / "missing")

    def test_commands(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["blocks", "list"]), 0)
            self.assertEqual(main(["blocks", "add", "price", str(self.project)]), 0)
        self.assertIn("priceBlock", output.getvalue())
        self.assertTrue((self.project / "film/blocks/price.js").is_file())
