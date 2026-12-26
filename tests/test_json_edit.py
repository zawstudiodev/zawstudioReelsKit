import json
import unittest

from reelskit.project.json_edit import set_list

FILM = """{
    "duration_s": 4, "size": [1080, 1920],

    "scenes": [{"text": "Zażółć: {\\"a\\"}, }"}],
    "font": "work/assets/fonts/A.ttf"
}
"""
ITEMS: list[dict[str, object]] = [{"file": "żółty.mp4", "exposure": 0.5}, {"file": "b.mp4"}]


class SetListTests(unittest.TestCase):
    def test_new_list_comes_last_and_keeps_the_rest_of_the_text(self) -> None:
        self.assertEqual(
            set_list(FILM, "corrections", ITEMS),
            FILM.removesuffix("\n}\n")
            + """,
    "corrections": [
        {"file": "żółty.mp4", "exposure": 0.5},
        {"file": "b.mp4"}
    ]
}
""",
        )

    def test_old_list_is_replaced_at_its_place(self) -> None:
        text = '{\n  "a": 1,\n  "list": [\n    {"file": "list"}\n  ],\n  "b": {"list": [1]}\n}'
        expected = '{\n  "a": 1,\n  "list": [\n    {"file": "b.mp4"}\n  ],\n  "b": {"list": [1]}\n}'
        self.assertEqual(set_list(text, "list", ITEMS[1:]), expected)

    def test_line_endings_stay_the_same(self) -> None:
        text = set_list(FILM.replace("\n", "\r\n"), "corrections", ITEMS)
        self.assertEqual(text.replace("\r\n", ""), set_list(FILM, "corrections", ITEMS).replace("\n", ""))

    def test_every_way_to_write_an_object_gives_the_same_data(self) -> None:
        data = {"a": [1, {"list": 2}], "text": '"list": [\\', "list": None, "b": True}
        for indent in (None, 0, 2, "\t"):
            for old in (data, {name: value for name, value in data.items() if name != "list"}):
                with self.subTest(indent=indent, old=old):
                    text = set_list(json.dumps(old, indent=indent), "list", ITEMS)
                    self.assertEqual(json.loads(text), old | {"list": ITEMS})
                    self.assertEqual(json.loads(set_list(text, "list", [])), old | {"list": []})


if __name__ == "__main__":
    unittest.main()
