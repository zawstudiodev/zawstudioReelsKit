import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit import plugins
from reelskit.cli.app import main
from reelskit.film import ffmpeg
from support import install_package, install_sample_plugin, scene, tiny_font, touch

FILM = {"duration_s": 4, "fps": 30, "size": [1080, 1920], "background": "#000000", "font": "main.ttf"}
REEL = {"slug": "reel", "format": "9:16", "fps": "auto", "resolution": "auto", "duration_s": 4, "elements": []}
GOOD = "REELSKIT_INTERFACE = 1\n"
NOT_USED = "the plugin {kind} {name} from other 1.0 is not used: "


class PluginTestCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(folder))
        self.packages = Path(folder).resolve() / "packages"
        self.packages.mkdir()
        self.enterContext(mock.patch.object(sys, "path", [str(self.packages), *sys.path]))
        self.enterContext(mock.patch.dict(sys.modules))
        touch(Path("main.ttf"), tiny_font("ADFRTYeortux "))
        self.film(scene(text="A", y=900, size=90))
        touch(Path("reel/data/reel.json"), json.dumps(REEL).encode())

    def film(self, *scenes: dict[str, Any], **changes: object) -> None:
        touch(Path("reel/data/film.json"), json.dumps(FILM | {"scenes": scenes} | changes).encode())

    def add(self, kind: plugins.Kind, name: str, code: str, package: str = "other") -> None:
        """Install a package with one plugin, the object ``part`` of its module."""
        sys.modules.pop(package, None)
        install_package(self.packages, package, "1.0", {plugins.GROUPS[kind]: {name: f"{package}:part"}}, code)

    def reels(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(list(arguments))
        return code, output.getvalue()

    def report(self, *arguments: str) -> dict[str, Any]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            main([*arguments, "--json"])
        content: dict[str, Any] = json.loads(output.getvalue())
        return content

    def codes(self, *arguments: str) -> list[str]:
        """Return the codes of the messages about plugins."""
        codes = (message["code"] for message in self.report(*arguments)["messages"])
        return [code for code in codes if code.startswith("plugin.")]


class SamplePluginTests(PluginTestCase):
    """The sample in ``examples/plugin`` works with this version of the kit."""

    def setUp(self) -> None:
        super().setUp()
        install_sample_plugin(self.packages)

    def test_list_shows_every_part(self) -> None:
        with mock.patch("shutil.which", return_value="ffmpeg"):
            listed = self.report("plugins")["data"]["plugins"]
        found = [(plugin["name"], plugin["kind"], plugin["state"]) for plugin in listed]
        self.assertEqual(
            found,
            [
                ("draft-mark", "provider", "ready"),
                ("placeholder-text", "check", "ready"),
                ("script", "command", "ready"),
            ],
        )
        self.assertIn("reelskit-sample-plugin", self.reels("plugins")[1])

    def test_check_adds_a_problem(self) -> None:
        self.assertEqual(self.codes("check", "reel"), ["plugin.used"])
        self.film(scene(text="Your text", y=900, size=90))
        code, output = self.reels("check", "reel")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] plugin placeholder-text: film.json still shows 'Your text'", output)

    def test_command_prints_the_texts(self) -> None:
        code, output = self.reels("script", "reel")
        self.assertEqual((code, output.splitlines()[-1].split()), (0, ["0", "s", "A"]))
        self.assertEqual(self.report("script", "reel")["data"], {"script": [["0 s", "A"]]})

    def test_engine_draws_the_film_and_the_output_names_it(self) -> None:
        def save(spec: object, root: Path, out: Path, *_: object) -> Path:
            drawn.append(spec)
            return touch(out)

        drawn: list[Any] = []
        with (
            mock.patch("shutil.which", return_value="ffmpeg"),
            mock.patch.object(ffmpeg, "render", save),
            mock.patch("reelskit.cli.render.voice_over_music", return_value=None),
            mock.patch("reelskit.cli.render.unexpected_parts", return_value=[]),
        ):
            result = self.report("render", "reel", "--provider", "draft-mark", "--skip-loudness")
        self.assertTrue(result["ok"], result)
        self.assertEqual([scene.text for scene in drawn[0].scenes], ["A", "DRAFT"])
        self.assertIn("plugin.used", [message["code"] for message in result["messages"]])
        self.assertEqual(result["data"]["plugins"][0]["package"], "reelskit-sample-plugin")
        self.assertEqual(result["data"]["engine"], "draft-mark")


class SafetyTests(PluginTestCase):
    """A plugin never replaces a part of the kit, and a broken one never stops the kit."""

    def assert_not_used(self, kind: plugins.Kind, name: str, reason: str) -> None:
        """Look at the list: it names the plugin with its reason and is not an error."""
        code, output = self.reels("plugins")
        self.assertEqual(code, 0)
        self.assertIn("not used", output.splitlines()[2])
        self.assertIn(f"[WARN] {NOT_USED.format(kind=kind, name=name)}{reason}", output)

    def test_nothing_is_installed(self) -> None:
        self.assertEqual(self.reels("plugins"), (0, "No plugins are installed\n"))
        self.assertEqual(self.report("plugins")["data"], {"plugins": []})

    def test_code_of_a_plugin_runs_only_when_it_is_needed(self) -> None:
        for kind in plugins.GROUPS:
            with self.subTest(kind):
                self.add(kind, "extra", "raise SystemExit('the plugin ran')")
                self.assertEqual(self.reels("version")[0], 0)
                with self.assertRaises(SystemExit) as end:
                    self.reels("--help")
                self.assertEqual(end.exception.code, 0)
        self.assertIn("extra", plugins.installed("command")[0].name)

    def test_engine_of_the_kit_stays_with_a_visible_line(self) -> None:
        self.add("provider", "ffmpeg", "raise SystemExit('the plugin ran')")
        warning = NOT_USED.format(kind="provider", name="ffmpeg") + "the kit has its own provider ffmpeg"
        with mock.patch("shutil.which", return_value=None):
            code, output = self.reels("render", "reel")
        self.assertEqual(code, 2)
        self.assertIn(f"[WARN] {warning}", output)
        self.assertIn("provider ffmpeg is not available", output)
        self.assert_not_used("provider", "ffmpeg", "the kit has its own provider ffmpeg")

    def test_command_of_the_kit_stays_with_a_visible_line(self) -> None:
        self.add("command", "version", "raise SystemExit('the plugin ran')")
        code, output = self.reels("version")
        self.assertEqual((code, output.splitlines()[-1].split()[0]), (0, "reels"))
        self.assertIn("is not used: the kit has its own command version", output)
        self.assertNotIn("is not used", self.reels("profiles")[1])
        self.assert_not_used("command", "version", "the kit has its own command version")

    def test_two_plugins_with_one_name_are_both_left_out(self) -> None:
        self.add("check", "extra", f"{GOOD}part = lambda project: ['found']", "first")
        self.add("check", "extra", f"{GOOD}part = lambda project: ['found']", "other")
        self.assertEqual(self.codes("check", "reel"), ["plugin.not_used", "plugin.not_used"])
        self.assert_not_used("check", "extra", "first 1.0 has the same name, uninstall one of them")

    def test_broken_check_is_a_warning(self) -> None:
        for code, reason in (
            ("import no_such_module", "it does not load, ModuleNotFoundError: No module named 'no_such_module'"),
            ("raise SystemExit(3)", "it does not load, SystemExit: 3"),
            (GOOD, "it does not load, AttributeError: "),
            ("part = list", "its module other does not set REELSKIT_INTERFACE"),
            ("REELSKIT_INTERFACE = 2", "it is made for plugin interface 2, and this version of the kit has 1"),
        ):
            with self.subTest(reason):
                self.add("check", "extra", code)
                result, output = self.reels("check", "reel")
                self.assertEqual(result, 0)
                self.assertIn(NOT_USED.format(kind="check", name="extra") + reason, output)
                self.assert_not_used("check", "extra", reason)

    def test_check_that_stops_is_a_warning(self) -> None:
        for body, reason in (
            ("raise KeyError('scenes')", "it stopped, KeyError: 'scenes'"),
            ("yield 'one'; raise ValueError('two')", "it stopped, ValueError: two"),
            ("return 'one text'", "it stopped, TypeError: a check returns a list of texts, not one text"),
            ("return 5", "it stopped, TypeError: 'int' object is not iterable"),
        ):
            with self.subTest(reason):
                self.add("check", "extra", f"{GOOD}def part(project): {body}")
                self.assertEqual(self.codes("check", "reel"), ["plugin.not_used"])
                self.assertIn(reason, self.reels("check", "reel")[1])

    def test_check_gets_only_a_project_with_valid_files(self) -> None:
        self.add("check", "extra", f"{GOOD}part = lambda project: ['found']")
        self.assertEqual(self.codes("check", "reel"), ["plugin.used", "plugin.problem"])
        self.film(scene(text="A", start=3, y=900, size=90))
        self.assertEqual((self.reels("check", "reel")[0], self.codes("check", "reel")), (1, []))

    def test_broken_engine_is_an_error_with_its_reason(self) -> None:
        wrong = "it must be an object with the name 'paper' and every part of RenderProvider"
        engine = "from reelskit.film.providers import FfmpegProvider\nclass Paper(FfmpegProvider):\n name = '{}'\n"
        self.film(scene(text="A", y=900, size=90), provider="paper")
        for code, reason in (
            ("1 / 0", "it does not load, ZeroDivisionError: division by zero"),
            (f"{GOOD}part = object()", wrong),
            (f"{GOOD}{engine.format('paper')}part = Paper", wrong),
            (f"{GOOD}{engine.format('other')}part = Paper()", wrong),
        ):
            with self.subTest(reason):
                self.add("provider", "paper", code)
                for command in (("check",), ("render",), ("cover", "--at", "1"), ("frames",)):
                    self.assertIn(f"is not used: {reason}", self.reels(*command, "reel")[1])
                self.assertEqual(self.codes("check", "reel"), ["plugin.not_used"])
                self.assert_not_used("provider", "paper", reason)

    def test_engine_without_its_program_is_not_ready(self) -> None:
        code = "from reelskit.film.providers import FfmpegProvider\nclass Paper(FfmpegProvider):\n name = 'paper'\n"
        self.add(
            "provider",
            "paper",
            f"{GOOD}{code} setup = 'install Paper 4'\n available = lambda self: False\npart = Paper()",
        )
        self.assertEqual(self.codes("plugins"), ["plugin.not_ready"])
        self.assertIn("is not ready: install Paper 4", self.reels("plugins")[1])
        self.film(scene(text="A", y=900, size=90), provider="paper")
        self.assertIn(
            "provider paper is not available on this computer: install Paper 4", self.reels("render", "reel")[1]
        )

    def test_unknown_engine_lists_the_ones_of_plugins(self) -> None:
        self.add("provider", "paper", "1 / 0")
        self.film(scene(text="A", y=900, size=90), provider="oil")
        self.assertIn("Available: ffmpeg, hyperframes, paper", self.reels("check", "reel")[1])

    def test_broken_command_is_an_error_only_when_it_is_called(self) -> None:
        for code, reason in (
            ("1 / 0", "it does not load, ZeroDivisionError: division by zero"),
            (f"{GOOD}def part(parser): parser.wrong()", "it stopped, AttributeError: "),
            (f"{GOOD}def part(parser): pass", "its function must return the function that runs the command"),
        ):
            with self.subTest(reason):
                self.add("command", "extra", code)
                result, output = self.reels("extra", "--fast")
                self.assertEqual(result, 2)
                self.assertIn(f"[FAIL] {NOT_USED.format(kind='command', name='extra')}{reason}", output)
                self.assertEqual(self.reels("version")[0], 0)
                self.assert_not_used("command", "extra", reason)

    def test_command_of_a_plugin_has_the_exit_code_of_its_function(self) -> None:
        for value, expected in (("1", 1), ("None", 0)):
            self.add("command", "extra", f"{GOOD}def part(parser): return lambda args: {value}")
            self.assertEqual(self.reels("extra")[0], expected)
            self.assertEqual(self.report("extra")["ok"], expected == 0)


if __name__ == "__main__":
    unittest.main()
