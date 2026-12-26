import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.cli.app import main
from reelskit.cli.mask import announce
from reelskit.project import captions
from reelskit.project.captions import Caption, Word
from reelskit.project.mask_notes import mask_of
from support import touch

PROJECT = Path("work/projects/film ż")
SPOKEN = Caption(0, 1.5, "damn good", (Word("damn", 0.25, 0.5), Word("good", 0.5, 1)))


class MaskCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.write("damn", "Smith")
        captions.save(PROJECT / "data/captions.json", [SPOKEN, Caption(1.5, 3, "says Anna Smith")])

    def write(self, *words: str) -> None:
        touch(PROJECT / "data/mask.json", json.dumps({"words": words}).encode())

    def output(self, *options: str, code: int = 0) -> str:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(main(["mask", str(PROJECT), *options]), code, output.getvalue())
        return output.getvalue()

    def answer(self, code: int = 0) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(self.output("--json", code=code))
        return found

    def test_every_moment_is_listed_for_a_check_by_a_person(self) -> None:
        lines = self.output().splitlines()
        self.assertTrue(lines[0].startswith("[WARN] captions.json: masked words without an exact time"))
        self.assertEqual(
            [" ".join(line.split()) for line in lines[3:5]],
            [
                "1 0:00.250 0:00.500 damn **** of the word",
                "2 0:01.500 0:03.000 Smith ***** of the whole caption",
            ],
        )
        self.assertEqual(lines[5], "[OK] words are masked at 2 moments, compare the list with the film")

    def test_answer_for_programs_holds_the_list_and_the_moments(self) -> None:
        data = self.answer()["data"]
        self.assertEqual((data["words"], data["style"], data["sound"]), (["damn", "Smith"], "stars", "bleep"))
        first = {"caption": 1, "start": 0.25, "end": 0.5, "word": "damn", "shown": "****", "exact": True}
        self.assertEqual(data["moments"][0], first)
        self.assertFalse(data["moments"][1]["exact"])

    def test_nothing_is_changed(self) -> None:
        before = {path: path.read_bytes() for path in PROJECT.rglob("*") if path.is_file()}
        self.output()
        self.assertEqual({path: path.read_bytes() for path in PROJECT.rglob("*") if path.is_file()}, before)

    def test_list_that_hides_nothing_gets_no_ok(self) -> None:
        self.write("Leeds")
        answer = self.answer()
        self.assertEqual([message["code"] for message in answer["messages"]], ["mask.not_found"])
        self.assertEqual(answer["data"]["moments"], [])

    def test_missing_parts_are_explained(self) -> None:
        self.write()
        self.assertIn(
            'for example {"words": ["damn", "Smith"], "style": "stars", "sound": "bleep"}', self.output(code=2)
        )
        (PROJECT / "data/mask.json").unlink()
        self.assertEqual(self.answer(code=2)["messages"][0]["code"], "mask.missing")
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(main(["mask", "work/projects/other"]), 2)
        self.assertIn("no such project", output.getvalue())

    def test_captions_with_wrong_times_are_refused(self) -> None:
        captions.save(PROJECT / "data/captions.json", [Caption(2, 1, "damn")])
        self.assertIn("[FAIL] captions.json: ", self.output(code=2))

    def test_render_names_the_number_of_moments_and_the_problems(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            announce(PROJECT, None)
            self.assertEqual(output.getvalue(), "")
            announce(PROJECT, mask_of(PROJECT))
        warning, count = output.getvalue().splitlines()
        self.assertTrue(warning.startswith("[WARN] captions.json: masked words without an exact time"))
        self.assertEqual(count, f"Words are masked at 2 moments, list them with `reels mask {PROJECT}`")


if __name__ == "__main__":
    unittest.main()
