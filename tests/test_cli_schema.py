import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.cli.app import main
from reelskit.project.json_schema import FILES, address, build_schema
from support import touch

PROJECT = Path("work", "projects", "my-film")


class SchemaCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def run_reels(self, *arguments: str) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(list(arguments)), 0, self.errors.getvalue())
        return output.getvalue()

    def values(self, *arguments: str) -> Any:
        return json.loads(self.run_reels(*arguments, "--json"))["data"]

    def test_without_a_file_every_schema_is_listed_with_its_address(self) -> None:
        rows = [line.split() for line in self.run_reels("schema").splitlines()[-len(FILES) :]]
        self.assertEqual(rows, [[file, address(file)] for file in FILES])
        listed = [{"file": file, "address": address(file)} for file in FILES]
        self.assertEqual(self.values("schema"), {"schemas": listed})

    def test_the_schema_of_a_file_is_printed_as_plain_json(self) -> None:
        self.assertEqual(json.loads(self.run_reels("schema", "film.json")), build_schema("film.json"))
        self.assertEqual(self.values("schema", "film.json"), {"schema": build_schema("film.json")})

    def test_an_unknown_file_names_the_known_ones(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            main(["schema", "films.json"])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("invalid choice: 'films.json'", self.errors.getvalue())
        self.assertIn("captions.json", self.errors.getvalue())

    def test_all_schemas_are_saved_and_never_replace_a_data_file(self) -> None:
        own = touch(PROJECT / "data" / "film.json", b"my own film")
        self.run_reels("schema", "--out", str(own.parent))
        self.assertEqual(own.read_bytes(), b"my own film")
        saved = {path.name for path in own.parent.glob("*.schema.json")}
        self.assertEqual(saved, {address(file).rpartition("/")[2] for file in FILES})
        self.assertEqual(json.loads((own.parent / "film.schema.json").read_bytes()), build_schema("film.json"))

    def test_one_schema_is_saved_in_a_new_folder(self) -> None:
        text = self.run_reels("schema", "captions.json", "--out", "new/schemas")
        self.assertIn(f"saved the schema of captions.json: {Path('new', 'schemas', 'captions.schema.json')}", text)
        self.assertEqual([path.name for path in Path("new", "schemas").iterdir()], ["captions.schema.json"])

    def test_a_new_project_names_its_schemas_and_an_old_one_works_without_them(self) -> None:
        self.run_reels("init", "my-film")
        for file in ("reel.json", "motion.json"):
            path = PROJECT / "data" / file
            document = json.loads(path.read_bytes())
            self.assertEqual(next(iter(document.items())), ("$schema", address(file)))
            self.run_reels("check", str(PROJECT))
            del document["$schema"]
            path.write_text(json.dumps(document), encoding="utf-8")
            self.run_reels("check", str(PROJECT))


if __name__ == "__main__":
    unittest.main()
