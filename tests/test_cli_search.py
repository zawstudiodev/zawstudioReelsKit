import contextlib
import io
import json
import tempfile
import unittest
from typing import Any

from reelskit.cli.app import main
from reelskit.project import workspace
from support import touch


class SearchCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def add_captions(self, name: str, content: str) -> None:
        touch(workspace.PROJECTS / name / "data" / "captions.json", content.encode())

    def search(self, text: str) -> dict[str, Any]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["search", text, "--json"]), 0, output.getvalue())
        answer: dict[str, Any] = json.loads(output.getvalue())
        return answer

    def codes(self, text: str) -> list[str]:
        return [message["code"] for message in self.search(text)["messages"]]

    def test_table_names_the_project_the_time_and_the_line(self) -> None:
        self.add_captions("sale", '{"captions": [{"start": 12.4, "end": 14, "text": "Follow\\nus"}]}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["search", "follow us"]), 0)
        self.assertEqual(output.getvalue().splitlines()[-1].split(), ["sale", "captions", "0:12.400", "Follow", "us"])
        (match,) = self.search("FOLLOW")["data"]["matches"]
        self.assertEqual((match["project"], match["start"], match["text"]), ("sale", 12.4, "Follow\nus"))

    def test_messages_say_why_nothing_is_shown(self) -> None:
        self.assertEqual(self.codes("hello"), ["search.no_projects"])
        self.add_captions("bad", "{")
        self.assertEqual(self.codes("hello"), ["search.unreadable", "search.nothing"])
        self.assertEqual(self.search("hello")["data"]["matches"], [])

    def test_scripts_and_post_texts_are_searched(self) -> None:
        home = workspace.PROJECTS / "sale"
        touch(home / "data" / "film.json", b'{"scenes": [{"start": 1, "end": 2, "text": "Autumn light"}]}')
        touch(home / "brief.md", b"# sale\nAutumn offer\n")
        touch(home / "publish.instagram.md", b"Autumn is here\n")
        touch(home / "alt.md", b"Leaves in autumn\n")
        matches = self.search("autumn")["data"]["matches"]
        self.assertEqual(
            [(match["source"], match["start"]) for match in matches],
            [("data/film.json", 1), ("brief.md", None), ("publish.instagram.md", None), ("alt.md", None)],
        )


if __name__ == "__main__":
    unittest.main()
