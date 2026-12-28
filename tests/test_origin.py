import contextlib
import io
import json
import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from reelskit.cli.app import main
from reelskit.project import assets, origin
from reelskit.project.credits import full_text, review

PARAMETERS = "a calm sea\nNegative prompt: rain\nSteps: 20, Sampler: Euler, Seed: 123, Model: base-v2"


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(**texts: str) -> bytes:
    header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
    notes = b"".join(chunk(b"tEXt", f"{key}\0{value}".encode("latin-1")) for key, value in texts.items())
    picture = chunk(b"IDAT", zlib.compress(b"\0\0")) + chunk(b"IEND", b"")
    return origin.PNG_SIGNATURE + header + notes + picture


class OriginTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.assets = self.root / "work" / "assets"
        (self.assets / "photos").mkdir(parents=True)
        self.file = self.assets / "photos" / "sea.png"

    def run_reels(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(arguments))
        return code, out.getvalue()

    def test_web_interface_text_is_read(self) -> None:
        self.file.write_bytes(png(parameters=PARAMETERS))
        found = origin.read_file(self.file)
        self.assertEqual((found["prompt"], found["seed"], found["model"]), ("a calm sea", "123", "base-v2"))

    def test_comfy_graph_gives_the_positive_prompt(self) -> None:
        graph = {
            "1": {"inputs": {"ckpt_name": "base.safetensors"}},
            "2": {"inputs": {"text": "a calm sea"}},
            "3": {"inputs": {"seed": 7, "positive": ["2", 0]}},
        }
        self.file.write_bytes(png(prompt=json.dumps(graph)))
        expected = {"tool": "ComfyUI", "model": "base.safetensors", "prompt": "a calm sea", "seed": "7"}
        self.assertEqual(origin.read_file(self.file), expected)

    def test_damaged_and_plain_files_say_nothing(self) -> None:
        for content in (b"not a picture", png(Software="Paint"), png(prompt="{broken"), png()[:30]):
            self.file.write_bytes(content)
            self.assertEqual(origin.read_file(self.file), {})

    def test_noted_fields_survive_a_scan_and_are_not_replaced(self) -> None:
        self.file.write_bytes(png(parameters=PARAMETERS))
        self.assertEqual(self.run_reels("assets", "scan")[0], 0)
        record = assets.load_manifest(self.assets)[0]
        self.assertEqual(self.run_reels("assets", "note", record.id, "--model", "mine", "--terms", "free")[0], 0)
        self.run_reels("assets", "scan")
        extra = assets.load_manifest(self.assets)[0].extra
        self.assertEqual((extra["model"], extra["terms"], extra["prompt"]), ("mine", "free", "a calm sea"))

    def test_credits_name_the_tool_and_never_the_prompt(self) -> None:
        self.file.write_bytes(png(parameters=PARAMETERS))
        self.run_reels("assets", "scan")
        found = review([Path("work/assets/photos/sea.png")], self.root)
        text = full_text(found.credits)
        self.assertIn("Made with AI: Stable Diffusion web UI, base-v2", text)
        self.assertNotIn("calm sea", text)

    def test_unknown_id_notes_nothing(self) -> None:
        code, out = self.run_reels("assets", "note", "nothing", "--tool", "x")
        self.assertEqual(code, 2)
        self.assertIn("nothing was noted", out)
        self.assertFalse((self.assets / os.fspath(assets.MANIFEST_NAME)).exists())

    def test_stripped_copy_keeps_the_picture(self) -> None:
        self.assertEqual(origin.without_texts(png(parameters=PARAMETERS)), png())


if __name__ == "__main__":
    unittest.main()
