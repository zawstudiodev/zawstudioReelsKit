import json
import unittest
from typing import Any

from reelskit.project.mask import MaskFile
from reelskit.project.masked_json import masked_json

RULES = MaskFile(("damn", "Anna Smith"))


class MaskedJsonTests(unittest.TestCase):
    def masked(self, document: Any) -> Any:
        content = masked_json(RULES, json.dumps(document).encode())
        return None if content is None else json.loads(content)

    def test_texts_and_words_are_hidden_and_the_other_fields_stay(self) -> None:
        first = {"start": 1, "end": 2, "text": "Damn, Anna", "color": "red"}
        words = [{"text": "Smith", "start": 2, "end": 2.5, "loud": True}, {"text": "sells", "start": 2.5}]
        document = {"title": "damn", "captions": [first, {"start": 2, "end": 3, "text": "Smith sells", "words": words}]}
        hidden = [words[0] | {"text": "*****"}, words[1]]
        self.assertEqual(
            self.masked(document),
            {
                "title": "damn",
                "captions": [
                    first | {"text": "****, ****"},
                    {"start": 2, "end": 3, "text": "***** sells", "words": hidden},
                ],
            },
        )

    def test_words_that_do_not_make_up_the_text_are_left_out(self) -> None:
        item = {"text": "damn good", "words": [{"text": "damn"}]}
        self.assertEqual(self.masked({"captions": [item]}), {"captions": [{"text": "**** good"}]})

    def test_strange_captions_reach_the_page_as_they_are(self) -> None:
        for items in ([], ["damn", None, 7], [{"text": 7}, {"words": "damn"}], [{"text": "bread", "words": [1]}]):
            with self.subTest(items=items):
                self.assertEqual(self.masked({"captions": items}), {"captions": items})

    def test_other_files_are_not_changed(self) -> None:
        for content in (b"{", b"\xff\xfe", b"[1]", b'"damn"', b'{"captions": {}}', b'{"words": ["damn"]}'):
            with self.subTest(content):
                self.assertIsNone(masked_json(RULES, content))

    def test_file_with_a_byte_order_mark_and_polish_letters_is_read(self) -> None:
        content = masked_json(RULES, '\ufeff{"captions": [{"text": "damn żółć"}]}'.encode())
        self.assertEqual(content, '{"captions": [{"text": "**** żółć"}]}'.encode())


if __name__ == "__main__":
    unittest.main()
