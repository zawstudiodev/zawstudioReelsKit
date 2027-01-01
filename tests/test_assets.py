import contextlib
import io
import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.cli.app import main
from reelskit.delivery.loop_preview import MARK
from reelskit.project import workspace
from reelskit.project.assets import (
    AssetRecord,
    load_manifest,
    safe_relative_path,
    save_manifest,
    scan,
    skipped,
    suggested_folders,
    verify,
)
from reelskit.schema import SpecError
from support import touch


class AssetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.font = touch(self.root / "fonts" / "a.ttf")

    def test_path_traversal_is_rejected(self) -> None:
        for path in ("../secret.ttf", "/etc/passwd", "C:/x.ttf", "a/../../b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_relative_path(path)

    def test_missing_license_and_changed_file_are_reported(self) -> None:
        problems = "\n".join(verify(self.root, [AssetRecord("font-a", "font", "fonts/a.ttf", "0" * 64)]))
        self.assertIn("missing license", problems)
        self.assertIn("SHA-256 does not match", problems)

    def test_scan_keeps_metadata_from_the_manifest(self) -> None:
        save_manifest(self.root, [AssetRecord("mine", "font", "fonts/a.ttf", "0" * 64, license="OFL-1.1")])
        records = scan(self.root).records
        self.assertEqual((records[0].id, records[0].license), ("mine", "OFL-1.1"))
        self.assertEqual(verify(self.root, records), [])

    def save_entries(self, *paths: str, content: bytes = b"song") -> list[AssetRecord]:
        """Write entries as after a scan and filled in by hand. The files themselves are not created."""
        sha, kinds = sha256(content).hexdigest(), {"music": "music", "photos": "photo"}
        records = [
            AssetRecord(f"id-{path}", kinds[path.split("/")[0]], path, sha, f"CC-{path}", "me", ("calm",))
            for path in paths
        ]
        save_manifest(self.root, [*load_manifest(self.root), *records])
        return records

    def test_a_renamed_or_moved_file_keeps_its_entry(self) -> None:
        for path in ("music/theme.mp3", "music/2026/song.mp3"):
            with self.subTest(path=path):
                self.save_entries("music/song.mp3")
                file = touch(self.root / path, b"song")
                result = scan(self.root)
                record = next(record for record in result.records if record.path == path)
                self.assertEqual((record.id, record.license), ("id-music/song.mp3", "CC-music/song.mp3"))
                self.assertEqual((record.source, record.tags), ("me", ("calm",)))
                self.assertEqual(result[1:], ([("music/song.mp3", path)], [], []))
                file.unlink()
                (self.root / "manifest.json").unlink()

    def test_a_file_moved_to_another_folder_gets_its_kind_and_keeps_the_id(self) -> None:
        self.save_entries("photos/logo.png")
        touch(self.root / "brand" / "logo.png", b"song")
        record = scan(self.root).records[0]
        self.assertEqual((record.id, record.kind, record.path), ("id-photos/logo.png", "brand", "brand/logo.png"))

    def test_a_copy_next_to_the_original_is_a_new_entry(self) -> None:
        original = self.save_entries("music/song.mp3")[0]
        for name in ("a-copy.mp3", "song.mp3"):
            touch(self.root / "music" / name, b"song")
        result = scan(self.root)
        records = {record.path: record for record in result.records}
        self.assertEqual(records["music/song.mp3"], original)
        self.assertEqual((records["music/a-copy.mp3"].id, records["music/a-copy.mp3"].notes), ("music-a-copy", {}))
        self.assertEqual(result.moved, [])

    def test_a_new_file_at_the_old_path_does_not_get_the_license(self) -> None:
        self.save_entries("music/song.mp3")
        touch(self.root / "music" / "theme.mp3", b"song")
        touch(self.root / "music" / "song.mp3", b"another song")
        result = scan(self.root)
        records = {record.path: record for record in result.records}
        self.assertEqual(records["music/theme.mp3"].license, "CC-music/song.mp3")
        self.assertEqual((records["music/song.mp3"].id, records["music/song.mp3"].notes), ("music-song", {}))
        self.assertEqual(result.moved, [("music/song.mp3", "music/theme.mp3")])

    def test_an_entry_goes_when_another_known_file_takes_its_path(self) -> None:
        self.save_entries("music/song.mp3")
        replaced = self.save_entries("music/theme.mp3", content=b"old theme")
        touch(self.root / "music" / "theme.mp3", b"song")
        result = scan(self.root)
        self.assertEqual([record.license for record in result.records], ["", "CC-music/song.mp3"])
        self.assertEqual(result[1:], ([("music/song.mp3", "music/theme.mp3")], [], replaced))

    def test_entries_with_the_same_content_prefer_the_file_name(self) -> None:
        first, second = self.save_entries("music/intro.mp3", "music/loop.mp3")
        touch(self.root / "music" / "2026" / "loop.mp3", b"song")
        result = scan(self.root)
        self.assertEqual(result.moved, [(second.path, "music/2026/loop.mp3")])
        self.assertEqual(result.missing, [first])
        touch(self.root / "music" / "opening.mp3", b"song")
        self.assertEqual(
            scan(self.root).moved, [(second.path, "music/2026/loop.mp3"), (first.path, "music/opening.mp3")]
        )

    def test_only_an_entry_filled_in_by_hand_outlives_its_file(self) -> None:
        filled = self.save_entries("music/song.mp3")[0]
        empty = AssetRecord("music-empty", "music", "music/empty.mp3", "0" * 64)
        sourced = AssetRecord("music-song", "music", "music/sourced.mp3", "1" * 64, source="me")
        save_manifest(self.root, [filled, empty, sourced])
        touch(self.root / "music" / "song.wav", b"new")
        result = scan(self.root)
        self.assertEqual(result[1:], ([], [filled, sourced], [empty]))
        self.assertEqual([record.id for record in result.records], ["font-a", "music-song-wav", filled.id, sourced.id])
        problems = verify(self.root, result.records, require_files=False)
        self.assertFalse([problem for problem in problems if filled.id in problem])
        save_manifest(self.root, result.records)
        touch(self.root / "music" / "song.mp3", b"song")
        again = scan(self.root)
        self.assertIn(filled, again.records)
        self.assertEqual(again[1:], ([], [sourced], []))

    def test_scan_keeps_fields_that_a_person_added(self) -> None:
        self.enterContext(contextlib.chdir(self.root))
        touch(workspace.ASSETS / "fonts" / "a.ttf")
        entry = {"id": "mine", "kind": "font", "path": "fonts/a.ttf", "sha256": "0"}
        added = {"license": "OFL-1.1", "author": "Zoë", "extra": {"paid": True}}
        content = json.dumps({"note": "ask first", "assets": [entry | added]}).encode()
        path = touch(workspace.ASSETS / "manifest.json", content)
        for _ in range(2):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["assets", "scan"]), 0)
            manifest = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual((manifest["note"], manifest["version"]), ("ask first", 1))
            self.assertEqual({name: manifest["assets"][0][name] for name in added}, added)

    def test_files_with_the_same_name_get_unique_ids(self) -> None:
        for name in ("logo.svg", "logo.png", "dark/logo.png", "light/logo.png", "logo"):
            touch(self.root / "brand" / name)
        self.font.unlink()
        records = scan(self.root).records
        self.assertEqual(len({record.id for record in records}), 5)
        self.assertEqual(verify(self.root, records), [])
        save_manifest(self.root, records)
        self.assertEqual(scan(self.root).records, records)

    def test_a_new_file_never_takes_an_id_from_the_manifest(self) -> None:
        touch(self.root / "brand" / "logo.svg")
        save_manifest(self.root, scan(self.root).records)
        touch(self.root / "brand" / "logo.png")
        ids = {record.path: record.id for record in scan(self.root).records}
        self.assertEqual((ids["brand/logo.svg"], ids["brand/logo.png"]), ("brand-logo", "brand-logo-png"))

    def test_repeated_ids_from_an_older_manifest_are_repaired(self) -> None:
        paths = ("brand/logo.png", "brand/logo.svg")
        for path in paths:
            touch(self.root / path)
        self.font.unlink()
        save_manifest(self.root, [AssetRecord("brand-logo", "brand", path, "", source="me") for path in paths])
        records = scan(self.root).records
        self.assertEqual([record.id for record in records], ["brand-logo", "brand-logo-svg"])
        self.assertEqual([record.source for record in records], ["me", "me"])

    def test_missing_files_are_optional_in_clean_clones(self) -> None:
        save_manifest(self.root, [AssetRecord("mine", "font", "fonts/a.ttf", "0" * 64, license="OFL-1.1")])
        records = scan(self.root).records
        self.font.unlink()
        self.assertEqual(verify(self.root, records), ["mine: missing file fonts/a.ttf"])
        self.assertEqual(verify(self.root, records, require_files=False), [])

    def test_manifest_round_trip(self) -> None:
        records = [AssetRecord("copy-1", "copy", "copy/a.txt", "f" * 64, tags=("hook",))]
        save_manifest(self.root, records)
        self.assertEqual(load_manifest(self.root), records)

    def test_system_and_dot_files_are_skipped_and_pruned_from_old_manifest(self) -> None:
        for rel in (
            "fonts/.DS_Store",
            "fonts/.gitkeep",
            "fonts/.cache/x.ttf",
            "photos/Thumbs.db",
            "photos/desktop.ini",
        ):
            touch(self.root / rel)
        save_manifest(
            self.root,
            [
                AssetRecord("font-.ds_store", "font", "fonts/.DS_Store", "0" * 64),
                AssetRecord("font-cached", "font", "fonts/.cache/x.ttf", "0" * 64),
                AssetRecord("photo-thumbs", "photo", "photos/Thumbs.db", "0" * 64),
            ],
        )
        records = scan(self.root).records
        self.assertEqual([record.path for record in records], ["fonts/a.ttf"])

    def test_preview_of_a_loop_is_not_material(self) -> None:
        for name in ("video/take.loop.mp4", "other/take.loop.mp4"):
            touch(self.root / name, MARK.encode())
        touch(self.root / "video" / "own.loop.mp4")
        self.assertEqual([record.path for record in scan(self.root).records], ["fonts/a.ttf", "video/own.loop.mp4"])
        self.assertEqual(skipped(self.root), [])

    def test_files_outside_the_known_folders_are_listed(self) -> None:
        outside = ("font/b.ttf", "loose.png", "pictures/2026/a.png", "pictures/manifest.json")
        system = (
            ".DS_Store",
            ".cache/x.png",
            "Thumbs.db",
            "manifest.json",
            "pictures/.hidden.png",
            "pictures/desktop.ini",
        )
        for name in (*outside, *system, "photos/a.png", "photos/pictures/b.png"):
            touch(self.root / name)
        (self.root / "empty").mkdir()
        self.assertEqual([path.as_posix() for path in skipped(self.root)], list(outside))

    def test_a_known_folder_in_other_letter_case_counts_when_the_system_reads_it(self) -> None:
        touch(self.root / "Photos" / "a.png")
        read = (self.root / "photos" / "a.png").exists()
        self.assertEqual([path.as_posix() for path in skipped(self.root)], [] if read else ["Photos/a.png"])

    def test_the_suggested_folder_fits_the_file_type(self) -> None:
        for name, folders in (
            ("font/a.TTF", ("fonts",)),
            ("songs/a.mp3", ("music",)),
            ("pictures/a.png", ("photos", "brand")),
            ("clips/a.mov", ("video",)),
            ("icons/a.lottie", ("animations",)),
            ("shop/bottle.glb", ("models",)),
            ("town.pmtiles", ("maps",)),
            (
                "notes.txt",
                ("animations", "brand", "copy", "fonts", "luts", "maps", "models", "music", "photos", "video"),
            ),
        ):
            with self.subTest(name=name):
                self.assertEqual(suggested_folders(Path(name)), folders)

    def test_damaged_manifests_name_the_file_the_entry_and_the_field(self) -> None:
        entry = '{"id": "a", "kind": "copy", "path": "copy/a.txt", "sha256": "f", "tags": null}'
        cases = {
            "[]": "manifest.json: must hold a JSON object",
            '{"assets": [1]}': "manifest.json: assets item 1 must be an object",
            '{"assets": null}': "manifest.json: assets must be a list",
            '{"assets": [' + entry + "]}": "manifest.json: assets item 1: tags must be a list of text",
            '{"assets": [\n': "manifest.json: invalid JSON",
            '{"assets": [{"id": "a"}]}': "manifest.json: assets item 1: missing field kind",
        }
        for content, message in cases.items():
            with self.subTest(content=content):
                (self.root / "manifest.json").write_text(content, encoding="utf-8")
                with self.assertRaises(SpecError) as caught:
                    load_manifest(self.root)
                self.assertIn(message, str(caught.exception))

    def test_every_damaged_entry_is_reported(self) -> None:
        (self.root / "manifest.json").write_text('{"assets": [1, {"id": "b"}]}', encoding="utf-8")
        with self.assertRaises(SpecError) as caught:
            load_manifest(self.root)
        self.assertEqual(caught.exception.problems[0], "manifest.json: assets item 1 must be an object")
        self.assertIn("manifest.json: assets item 2: missing field kind", caught.exception.problems)


class AddTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.song = touch(Path("Old Song.mp3"), b"sound")
        self.root = workspace.ASSETS

    def add(self, *options: str, file: Path | None = None, code: int = 0) -> dict[str, Any]:
        output = io.StringIO()
        command = ["assets", "add", str(file or self.song), "--license", "CC0 1.0", *options, "--json"]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(command), code, output.getvalue())
        answer: dict[str, Any] = json.loads(output.getvalue())
        return answer

    def test_file_is_copied_and_listed_with_its_license(self) -> None:
        answer = self.add("--source", "https://example.com/song")
        (record,) = load_manifest(self.root)
        self.assertEqual((record.id, record.kind, record.path), ("music-old-song", "music", "music/Old Song.mp3"))
        self.assertEqual((record.license, record.source), ("CC0 1.0", "https://example.com/song"))
        self.assertEqual((self.root / record.path).read_bytes(), b"sound")
        self.assertEqual(self.song.read_bytes(), b"sound")
        self.assertEqual(verify(self.root, [record]), [])
        self.assertEqual(answer["data"]["entry"]["sha256"], sha256(b"sound").hexdigest())
        self.assertEqual(len(answer["files"]), 2)

    def test_kind_can_be_chosen(self) -> None:
        self.add("--kind", "brand", file=touch(Path("logo.png"), b"logo"))
        self.add("--kind", "copy", file=touch(Path("claim.txt"), b"claim"))
        self.assertEqual([record.path for record in load_manifest(self.root)], ["brand/logo.png", "copy/claim.txt"])

    def test_file_in_its_folder_only_gets_an_entry(self) -> None:
        answer = self.add(file=touch(self.root / "music" / "there.mp3", b"there"))
        self.assertEqual(len(answer["files"]), 1)
        self.assertEqual(load_manifest(self.root)[0].path, "music/there.mp3")

    def test_nothing_is_replaced_or_listed_twice(self) -> None:
        touch(self.root / "music" / "Old Song.mp3", b"other")
        self.assertIn("another file is at", self.add(code=2)["messages"][0]["text"])
        self.assertEqual((self.root / "music" / "Old Song.mp3").read_bytes(), b"other")
        self.assertEqual(load_manifest(self.root), [])
        first = touch(Path("a.mp3"), b"a")
        self.add(file=first)
        (self.root / "music" / "a.mp3").unlink()
        for file in (first, touch(Path("b.mp3"), b"a"), touch(Path("new") / "A.mp3", b"new")):
            self.assertEqual(self.add(file=file, code=2)["messages"][0]["code"], "assets.not_added", file)
        self.assertEqual(len(load_manifest(self.root)), 1)

    def test_unusable_input_is_refused(self) -> None:
        for file in (touch(Path("notes.xyz")), touch(Path(".hidden.mp3")), Path("missing.mp3")):
            self.add(file=file, code=2)
        self.add("--license", " ", code=2)
        self.assertFalse(self.root.exists())


class RemoveAssetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.file = touch(workspace.ASSETS / "music" / "song.wav", b"song")
        save_manifest(workspace.ASSETS, [AssetRecord("song", "music", "music/song.wav", "0" * 64, "CC0")])

    def remove(self, *options: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["assets", "remove", "song", *options])
        return code, output.getvalue()

    def test_an_unused_asset_goes_with_its_entry(self) -> None:
        with mock.patch("builtins.input", return_value="y"):
            self.assertEqual(self.remove()[0], 0)
        self.assertFalse(self.file.exists())
        self.assertEqual(load_manifest(workspace.ASSETS), [])

    def test_the_asset_stays_without_a_yes(self) -> None:
        for answer, code in (("n", 0), (EOFError, 2)):
            with self.subTest(answer=answer), mock.patch("builtins.input", side_effect=[answer]):
                self.assertEqual(self.remove()[0], code)
        self.assertEqual(self.remove("--json")[0], 2)
        self.assertTrue(self.file.exists())
        self.assertEqual(len(load_manifest(workspace.ASSETS)), 1)

    def test_an_asset_that_a_film_uses_stays(self) -> None:
        touch(workspace.PROJECTS / "promo" / "film.json", b'{"music": "work/assets/music/song.wav"}')
        code, output = self.remove("--yes")
        self.assertEqual(code, 1)
        self.assertIn("used by promo", output)
        self.assertTrue(self.file.exists())

    def test_the_entry_of_a_missing_file_can_go(self) -> None:
        self.file.unlink()
        self.assertEqual(self.remove("--yes")[0], 0)
        self.assertEqual(load_manifest(workspace.ASSETS), [])


if __name__ == "__main__":
    unittest.main()
