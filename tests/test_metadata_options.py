import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import build_parser
from reelskit.motion import spec as motion
from reelskit.schema import SpecError


def film(folder: Path, chapters: str) -> Path:
    path = folder / "motion.json"
    path.write_text(f'{{"page": "page.html", "duration": 90, "chapters": {chapters}}}', encoding="utf-8")
    return path


class MetadataOptionTests(unittest.TestCase):
    def test_export_and_batch_take_no_metadata(self) -> None:
        parser = build_parser()
        for words in (["export", "p", "--no-metadata"], ["batch", "p", "rows.csv", "--no-metadata"]):
            self.assertTrue(parser.parse_args(words).no_metadata, words)

    def test_animated_film_reads_its_chapters(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = film(Path(folder), '[{"start": 0, "name": "Intro"}, {"start": 30, "name": "Price"}]')
            self.assertEqual([chapter.name for chapter in motion.load_spec(path).chapters], ["Intro", "Price"])

    def test_chapters_out_of_order_are_refused(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = film(Path(folder), '[{"start": 30, "name": "a"}, {"start": 10, "name": "b"}]')
            with self.assertRaisesRegex(SpecError, "chapter"):
                motion.load_spec(path)


if __name__ == "__main__":
    unittest.main()
