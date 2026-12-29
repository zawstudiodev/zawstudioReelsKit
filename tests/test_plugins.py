from __future__ import annotations

import contextlib
import io
import os
import sys
import unittest
import unittest.mock as mock
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

from reelskit import plugins
from reelskit.cli.app import main
from reelskit.film.providers import PROVIDERS
from support import ROOT


class Engine:
    api_version = 1
    name = "demo"
    setup = ""

    def available(self) -> bool:
        return True

    def render(self, *args: Any) -> None:
        pass

    def still(self, *args: Any) -> None:
        pass

    def stills(self, *args: Any) -> None:
        pass


class Old:
    api_version = 0


class Replacing(Engine):
    name = "ffmpeg"


class Raising:
    api_version = 1

    def check(self, project: Path) -> list[str]:
        raise KeyError("boom")


# The entry points in these tests name the objects in strings.
__all__ = ["engine", "old", "raising", "replacing"]

engine, old, replacing, raising = Engine(), Old(), Replacing(), Raising()


def found(name: str, value: str, group: str, package: str = "demo-pack") -> plugins.Found:
    return plugins.Found(group, name, package, "1.0", EntryPoint(name, value, group))


class PluginTests(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(self._unload)

    def _unload(self) -> None:
        with mock.patch.dict(os.environ, {plugins.ENABLE_VARIABLE: ""}):
            plugins.load()

    def _load(self, *items: plugins.Found, enabled: str = "Demo_Pack") -> plugins.Loaded:
        with (
            mock.patch.object(plugins, "installed", return_value=list(items)),
            mock.patch.dict(os.environ, {plugins.ENABLE_VARIABLE: enabled}),
        ):
            return plugins.load()

    def test_nothing_is_imported_until_the_user_turns_it_on(self) -> None:
        loaded = self._load(found("demo", "no_such_module:x", plugins.PROVIDER_GROUP), enabled="")
        self.assertEqual((loaded.providers, loaded.warnings), ({}, []))

    def test_provider_is_added_and_removed_again(self) -> None:
        self._load(found("demo", f"{__name__}:engine", plugins.PROVIDER_GROUP))
        self.assertIn("demo", PROVIDERS)
        self._load(enabled="")
        self.assertNotIn("demo", PROVIDERS)

    def test_bad_plugins_leave_a_warning_and_replace_nothing(self) -> None:
        built_in = PROVIDERS["ffmpeg"]
        loaded = self._load(
            found("ffmpeg", f"{__name__}:replacing", plugins.PROVIDER_GROUP),
            found("old", f"{__name__}:old", plugins.CHECK_GROUP),
            found("gone", "no_such_module:x", plugins.CHECK_GROUP),
            enabled="demo-pack,other",
        )
        self.assertIs(PROVIDERS["ffmpeg"], built_in)
        text = "\n".join(loaded.warnings)
        for part in ("cannot replace it", "interface version 0", "ModuleNotFoundError", "the name other"):
            self.assertIn(part, text)

    def test_failing_check_is_a_problem(self) -> None:
        self._load(found("raising", f"{__name__}:raising", plugins.CHECK_GROUP))
        ran, problems = plugins.check_project(Path("x"))
        self.assertEqual(ran, ["raising from demo-pack 1.0"])
        self.assertIn("its check failed, KeyError", problems[0])

    def test_sample_plugin_adds_a_command(self) -> None:
        item = found("hello", "reels_sample_plugin:hello", plugins.COMMAND_GROUP)
        out = io.StringIO()
        with (
            mock.patch.object(sys, "path", [str(ROOT / "examples/plugin/src"), *sys.path]),
            mock.patch.object(plugins, "installed", return_value=[item]),
            mock.patch.dict(os.environ, {plugins.ENABLE_VARIABLE: "demo-pack"}),
            contextlib.redirect_stdout(out),
        ):
            self.assertEqual(main(["hello"]), 0)
        self.assertIn("hello from the sample plugin", out.getvalue())

    def test_list_shows_the_state(self) -> None:
        out = io.StringIO()
        item = found("demo", "no_such_module:x", plugins.CHECK_GROUP)
        with mock.patch.object(plugins, "installed", return_value=[item]), contextlib.redirect_stdout(out):
            self.assertEqual(main(["plugins"]), 0)
        self.assertIn("off", out.getvalue())


if __name__ == "__main__":
    unittest.main()
