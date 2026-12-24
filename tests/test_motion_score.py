import tempfile
import unittest
from pathlib import Path

from reelskit.motion.score import run_score
from support import touch


class ScoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "score.py"

    def test_sound_of_the_score_is_returned(self) -> None:
        touch(self.file, b"def compose():\n    return [1, 2]\n")
        self.assertEqual(run_score(self.file, "film/score.py"), [1, 2])

    def test_every_mistake_in_the_score_is_explained(self) -> None:
        for code, message in (
            ("volume = 1", "film/score.py has no compose() function"),
            ("compose = 1", "film/score.py has no compose() function"),
            ("def compose():\n    track = 1", "compose() in film/score.py returns nothing, end it with return"),
            ("def compose(:\n    pass", "film/score.py: SyntaxError: "),
            ("import nothing_like_this", "film/score.py, line 1: ModuleNotFoundError: No module named"),
            ("def compose():\n\n    return synht.kick()", "film/score.py, line 3: NameError: name 'synht'"),
            ("import json\ndef compose():\n    return json.loads('')", "film/score.py, line 3: JSONDecodeError: "),
        ):
            touch(self.file, code.encode())
            with self.subTest(code), self.assertRaises(ValueError) as caught:
                run_score(self.file, "film/score.py")
            self.assertTrue(str(caught.exception).startswith(message), caught.exception)

    def test_syntax_error_names_its_line(self) -> None:
        touch(self.file, b"volume = 1\ndef compose(:\n    pass\n")
        with self.assertRaisesRegex(ValueError, r"\(score\.py, line 2\)"):
            run_score(self.file, "film/score.py")


if __name__ == "__main__":
    unittest.main()
