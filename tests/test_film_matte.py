import contextlib
import io
import json
import tempfile
import unittest
import unittest.mock as mock
from pathlib import Path

from reelskit.cli.app import main
from reelskit.cli.matte import note_matte
from reelskit.film.matte import key_matte, matte_file, rembg_masker, usable_model
from reelskit.motion.clips import Cut, Recording, cut_arguments


class MatteTest(unittest.TestCase):
    def test_a_model_without_commercial_use_or_license_is_refused(self) -> None:
        self.assertEqual(usable_model("u2net_human_seg").license, "Apache-2.0")
        for name, reason in (("bria-rmbg", "refused"), ("other", "not known")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, reason):
                usable_model(name)

    def test_the_model_runs_through_rembg(self) -> None:
        rembg, numpy = mock.Mock(), mock.Mock()
        numpy.ascontiguousarray.return_value.tobytes.return_value = b"\xff\x00"
        with mock.patch("importlib.import_module", side_effect=[rembg, numpy]):
            mask = rembg_masker("u2net")
        self.assertEqual(mask(b"\x00" * 6, 2, 1), b"\xff\x00")
        rembg.new_session.assert_called_once_with("u2net")
        self.assertTrue(rembg.remove.call_args.kwargs["only_mask"])

    def test_a_missing_package_is_named(self) -> None:
        with (
            mock.patch("importlib.import_module", side_effect=ImportError),
            self.assertRaisesRegex(RuntimeError, "rembg"),
        ):
            rembg_masker("u2net")

    def test_a_wrong_key_color_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            key_matte(Path("a.mp4"), "green:0.5", Path("out.mp4"))

    def test_the_mask_is_noted_in_the_manifest_of_the_clip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets = root / "work" / "assets"
            (assets / "video").mkdir(parents=True)
            clip = assets / "video" / "me.mp4"
            for file in (clip, matte_file(clip)):
                file.write_bytes(file.name.encode())
            entry = {"id": "me", "kind": "video", "path": "video/me.mp4", "sha256": "0", "license": "own"}
            (assets / "manifest.json").write_text(json.dumps({"version": 1, "assets": [entry]}), encoding="utf-8")
            made = {"model": "u2net", "model_license": "Apache-2.0"}
            for _ in range(2):
                self.assertEqual(note_matte(clip, matte_file(clip), made, root), "work/assets/manifest.json")
            entries = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))["assets"]
            self.assertEqual([item["path"] for item in entries], ["video/me.mp4", "video/me.matte.mp4"])
            self.assertEqual((entries[1]["license"], entries[1]["model_license"]), ("own", "Apache-2.0"))

    def test_the_model_license_is_noted_for_a_clip_without_an_entry(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets = root / "work" / "assets"
            (assets / "video").mkdir(parents=True)
            clip = assets / "video" / "me.mp4"
            matte_file(clip).write_bytes(b"mask")
            made = {"model": "u2net", "model_license": "Apache-2.0"}
            outside = root / "me.mp4"
            matte_file(outside).write_bytes(b"mask")
            self.assertIsNone(note_matte(outside, matte_file(outside), made, root))
            self.assertEqual(note_matte(clip, matte_file(clip), made, root), "work/assets/manifest.json")
            (entry,) = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))["assets"]
            self.assertEqual((entry["path"], entry["model_license"]), ("video/me.matte.mp4", "Apache-2.0"))
            self.assertEqual(entry.get("license", ""), "")

    def test_the_command_writes_the_license_of_the_chosen_model(self) -> None:
        def save(clip: Path, masker: object, out: Path) -> None:
            out.write_bytes(b"mask")

        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "work" / "assets" / "me.mp4"
            clip.parent.mkdir(parents=True)
            clip.write_bytes(b"clip")
            with (
                contextlib.chdir(folder),
                contextlib.redirect_stdout(io.StringIO()),
                mock.patch("reelskit.cli.matte.rembg_masker"),
                mock.patch("reelskit.cli.matte.model_matte", save),
            ):
                self.assertEqual(main(["matte", "work/assets/me.mp4", "--model", "birefnet-portrait"]), 0)
            (entry,) = json.loads((clip.parent / "manifest.json").read_text(encoding="utf-8"))["assets"]
        self.assertEqual((entry["model"], entry["model_license"]), ("birefnet-portrait", "MIT"))

    def test_the_animated_film_joins_picture_and_mask(self) -> None:
        cut = Cut("clip", Path("a.mp4"), 0, 1, 30, (0,), matte=Path("a.matte.mp4"))
        recording = Recording(640, 360, pixels=(640, 360))
        command = cut_arguments(cut, recording, (640, 360), range(1), Path(), recording)
        self.assertEqual(command.count("-i"), 2)
        self.assertIn("alphamerge", " ".join(command))
        self.assertTrue(command[-1].endswith("%06d.png"))


if __name__ == "__main__":
    unittest.main()
