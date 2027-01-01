import contextlib
import json
import subprocess
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path
from typing import Any

from reelskit.cli.app import main
from reelskit.cli.codes import identify
from reelskit.delivery import sign
from reelskit.film.captions import label_problems, with_captions
from reelskit.film.scene import AiLabel
from reelskit.project import ai_label
from reelskit.project.config import validate_config
from support import film_spec, quiet, touch

PHOTO = "work/assets/photo/face.png"


class OriginTests(unittest.TestCase):
    def test_noted_origin_decides(self) -> None:
        self.assertTrue(ai_label.is_ai({"origin": "ai-edited"}))
        self.assertTrue(ai_label.is_ai({"model": "x"}))
        self.assertFalse(ai_label.is_ai({"origin": "drawn", "tool": "x"}))
        self.assertFalse(ai_label.is_ai({"terms": "own"}))

    def test_decision_is_a_known_word(self) -> None:
        config = {"slug": "a", "format": "9:16", "resolution": "auto", "fps": "auto", "duration_s": 8, "elements": []}
        self.assertEqual(validate_config(config | {"ai_label": "in-post"}), [])
        self.assertIn("ai_label", " ".join(validate_config(config | {"ai_label": "no"})))


class ReminderTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        here = contextlib.chdir(self.root)
        here.__enter__()
        self.addCleanup(here.__exit__, None, None, None)
        self.project = self.root / "work" / "projects" / "a"
        touch(self.root / PHOTO)
        record = {"id": "face", "kind": "photo", "path": "photo/face.png", "license": "own", "source": ""}
        self.write("work/assets/manifest.json", {"version": 1, "assets": [record | {"sha256": "0" * 64}]})
        self.film: dict[str, Any] = {"logo": PHOTO}
        self.config: dict[str, Any] = {"language": "pl"}
        self.save()

    def write(self, name: str, data: object) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def save(self) -> None:
        self.write("work/projects/a/data/film.json", self.film)
        self.write("work/projects/a/data/reel.json", self.config)

    def notes(self) -> list[str]:
        return ai_label.notes(self.project, self.root)

    def note_as_generated(self) -> None:
        with quiet():
            code = main(["assets", "note", "face", "--origin", "ai-generated", "--tool", "Tool"])
        self.assertEqual(code, 0)

    def test_film_without_ai_has_no_message(self) -> None:
        self.assertEqual(self.notes(), [])

    def test_warns_until_the_decision_is_saved(self) -> None:
        self.note_as_generated()
        [message] = self.notes()
        self.assertIn(PHOTO, message)
        self.assertIn(ai_label.POST_TEXTS["pl"], message)
        self.assertEqual(identify(message)[0], "ai.label_needed")
        self.config["ai_label"] = "in-post"
        self.save()
        self.assertEqual(self.notes(), [])

    def test_label_promised_in_the_film_must_be_there(self) -> None:
        self.config["ai_label"] = "in-film"
        self.save()
        self.assertEqual(identify(self.notes()[0])[0], "ai.label_missing")
        self.film["ai_label"] = {"text": "Made with AI"}
        self.save()
        self.assertEqual(self.notes(), [])


class LabelTests(unittest.TestCase):
    def test_label_becomes_the_top_scene_until_the_end(self) -> None:
        spec = film_spec(ai_label={"text": "Made with AI", "start": 1})
        shown = with_captions(spec, Path.cwd()).scenes[-1]
        self.assertEqual((shown.text, shown.start, shown.end), ("Made with AI", 1, spec.duration_s))
        self.assertIsNone(with_captions(spec, Path.cwd()).ai_label)

    def test_label_grows_with_the_film(self) -> None:
        label = film_spec(ai_label={"text": "AI", "y": 200, "size": 40}).scaled(0.5).ai_label
        assert label
        self.assertEqual((label.y, label.size), (100, 20))

    def test_label_outside_the_film_is_refused(self) -> None:
        spec = film_spec(ai_label={"text": "AI", "start": 500})
        self.assertIn("ai_label", label_problems(spec, Path.cwd())[0])
        with self.assertRaises(ValueError):
            AiLabel(" ")


class SignTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.project = root / "project"
        self.film = touch(self.project / "film.mp4")
        self.cert, self.key = touch(root / "cert.pem"), touch(root / "key.pem", b"SECRET")
        self.seen: dict[str, Any] = {}

    def fake(self, command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        self.seen = json.loads(Path(command[command.index("--manifest") + 1]).read_text(encoding="utf-8"))
        Path(command[command.index("--output") + 1]).write_bytes(b"signed")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    def test_passes_paths_and_the_ai_source_without_copying_the_key(self) -> None:
        with mock.patch("reelskit.delivery.sign.subprocess.run", self.fake):
            target = sign.sign("c2patool", self.film, self.cert, self.key, "es256", True, self.project)
        self.assertEqual(target.name, "film.signed.mp4")
        self.assertEqual(self.seen["private_key"], str(self.key.resolve()))
        self.assertNotIn("SECRET", json.dumps(self.seen))
        self.assertEqual(self.seen["assertions"][0]["data"]["actions"][0]["digitalSourceType"], sign.AI_SOURCE)

    def test_names_a_source_type_without_ai_material_too(self) -> None:
        with mock.patch("reelskit.delivery.sign.subprocess.run", self.fake):
            sign.sign("c2patool", self.film, self.cert, self.key, "es256", False, self.project)
        self.assertEqual(self.seen["assertions"][0]["data"]["actions"][0]["digitalSourceType"], sign.MIXED_SOURCE)

    def test_refuses_a_key_in_the_project(self) -> None:
        key = touch(self.project / "key.pem")
        with self.assertRaisesRegex(ValueError, "outside"):
            sign.sign("c2patool", self.film, self.cert, key, "es256", False, self.project)

    def test_says_when_the_tool_is_missing(self) -> None:
        with (
            mock.patch("reelskit.delivery.sign.shutil.which", return_value=None),
            self.assertRaisesRegex(RuntimeError, "PATH"),
        ):
            sign.find_tool()


if __name__ == "__main__":
    unittest.main()
