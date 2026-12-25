import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit import defaults
from reelskit.cli.app import main
from support import touch

PROJECT = Path("work/projects/reel")


class ConfigCase(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def run_reels(self, *arguments: str) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = main(list(arguments))
        return code, output.getvalue(), errors.getvalue()

    def data(self, *arguments: str) -> dict[str, Any]:
        code, output, _ = self.run_reels(*arguments, "--json")
        self.assertEqual(code, 0, output)
        data: dict[str, Any] = json.loads(output)["data"]
        return data


class ConfigCommandTests(ConfigCase):
    def test_built_in_values_without_a_file(self) -> None:
        code, output, errors = self.run_reels("config")
        self.assertEqual((code, errors), (0, ""))
        rows = [line.split("  ")[0] for line in output.splitlines()]
        self.assertEqual(rows[2:7], list(defaults.SETTINGS))
        self.assertIn("There is no reels.toml here or in your folder.", output)
        self.assertRegex(output, r"output +out/ in every project +built-in value")

    def test_every_value_names_its_source(self) -> None:
        home = Path("home").resolve()
        touch(home / "reels.toml", b"workers = 2\nquality = 'draft'")
        touch(Path("reels.toml"), b"workers = 3\noutput = 'films'")
        with mock.patch.object(defaults, "user_folder", return_value=home):
            data = self.data("config")
        self.assertEqual(data["settings"]["workers"], {"value": 3, "source": "set in reels.toml"})
        self.assertEqual(data["settings"]["quality"], {"value": "draft", "source": "set in ~/reels.toml"})
        self.assertEqual(data["settings"]["platform"], {"value": "all", "source": "built-in value"})
        self.assertEqual(data["settings"]["output"], {"value": "films", "source": "set in reels.toml"})
        self.assertEqual(data["config_files"], ["reels.toml", str(home / "reels.toml")])

    def test_project_wins_over_the_file(self) -> None:
        self.assertEqual(self.run_reels("init", "reel", "--platform", "youtube")[0], 0)
        touch(Path("reels.toml"), b"platform = 'tiktok'\nquality = 'draft'\noutput = 'films'")
        settings = self.data("config", str(PROJECT))["settings"]
        self.assertEqual(settings["platform"], {"value": "youtube", "source": "set in reel.json"})
        self.assertEqual(settings["quality"], {"value": "draft", "source": "set in reels.toml"})
        self.assertEqual(settings["output"], {"value": str(Path("films/reel")), "source": "set in reels.toml"})

    def test_missing_project_is_an_error(self) -> None:
        code, _, errors = self.run_reels("config", "work/projects/nothing")
        self.assertEqual(code, 2)
        self.assertRegex(errors, r"^\[FAIL\] no such project: ")


class EveryCommandTests(ConfigCase):
    def test_unknown_name_is_a_warning_of_every_command(self) -> None:
        touch(Path("reels.toml"), b"platfrom = 'tiktok'")
        code, output, errors = self.run_reels("profiles")
        self.assertEqual((code, errors), (0, "[WARN] reels.toml: unknown name platfrom, did you mean platform?\n"))
        self.assertIn("tiktok", output)

    def test_wrong_file_stops_every_command(self) -> None:
        touch(Path("reels.toml"), b"workers = 0\napi_key = 'hunter2'")
        for command in (["config"], ["init", "reel"], ["profiles"]):
            with self.subTest(command):
                code, output, errors = self.run_reels(*command)
                self.assertEqual((code, output), (2, ""))
                self.assertIn("reels.toml: a secret does not belong here, move api_key", errors)
                self.assertNotIn("hunter2", errors)
        self.assertFalse(PROJECT.exists())

    def test_new_project_takes_the_platform_and_leaves_the_quality_open(self) -> None:
        touch(Path("reels.toml"), b"platform = 'tiktok'\nquality = 'draft'")
        self.assertEqual(self.run_reels("init", "reel")[0], 0)
        self.assertEqual(self.run_reels("init", "other", "--platform", "youtube")[0], 0)
        reel = json.loads((PROJECT / "data" / "reel.json").read_text(encoding="utf-8"))
        other = json.loads(Path("work/projects/other/data/reel.json").read_text(encoding="utf-8"))
        self.assertEqual((reel["platform"], other["platform"]), ("tiktok", "youtube"))
        self.assertNotIn("quality", reel)
        settings = self.data("recommend", str(PROJECT))["settings"]
        self.assertEqual((settings["quality"], settings["quality_source"]), ("draft", "set in reels.toml"))

    def test_list_finds_the_films_in_the_output_folder(self) -> None:
        self.assertEqual(self.run_reels("init", "reel")[0], 0)
        touch(Path("reels.toml"), b"output = 'work/films'")
        film = touch(Path("work/films/reel/reel.mp4"))
        self.assertEqual(self.data("list")["projects"][0]["film"], film.as_posix())

    def test_render_uses_every_default_until_an_option_is_given(self) -> None:
        self.assertEqual(self.run_reels("init", "reel")[0], 0)
        touch(Path("reels.toml"), b"quality = 'draft'\nworkers = 2\noutput = 'work/films'")
        for options, quality, workers in (((), "draft", 2), (("--quality", "master", "--workers", "5"), "master", 5)):
            with self.subTest(options), mock.patch("reelskit.motion.render.render", side_effect=ValueError) as render:
                self.run_reels("render", str(PROJECT), *options)
                self.assertEqual(render.call_args.kwargs["workers"], workers)
                self.assertEqual(render.call_args.kwargs["quality"].name, quality)
                self.assertEqual(render.call_args.args[2], Path("work/films/reel/reel.mp4"))
