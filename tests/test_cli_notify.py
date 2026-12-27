from __future__ import annotations

import argparse
import contextlib
import io
import unittest
from pathlib import Path
from unittest.mock import patch

from reelskit.cli import notify
from reelskit.cli.app import main


class NotifiedTests(unittest.TestCase):
    def test_without_the_option_nothing_is_shown(self) -> None:
        with patch("reelskit.integrations.notification.show") as show:
            self.assertEqual(_run(_ending(0), wanted=False), 0)
        show.assert_not_called()

    def test_notification_tells_how_the_command_ended(self) -> None:
        for code, result in ((0, "finished"), (1, "finished with problems")):
            with self.subTest(code), patch("reelskit.integrations.notification.show") as show:
                self.assertEqual(_run(_ending(code)), code)
            show.assert_called_once_with("ZAWStudio Reels Kit", f"reels render demo: {result}")

    def test_failed_command_keeps_its_error(self) -> None:
        with patch("reelskit.integrations.notification.show") as show, self.assertRaises(ValueError):
            _run(_fail)
        show.assert_called_once_with("ZAWStudio Reels Kit", "reels render demo: failed")

    def test_stopped_command_says_nothing(self) -> None:
        with (
            patch("reelskit.integrations.notification.show") as show,
            self.assertRaises(KeyboardInterrupt),
        ):
            _run(_stop)
        show.assert_not_called()

    def test_dry_run_says_nothing(self) -> None:
        args = argparse.Namespace(command="export", project_dir=Path("demo"), notify=True, dry_run=True)
        with patch("reelskit.integrations.notification.show") as show:
            self.assertEqual(notify.notified(_ending(0))(args), 0)
        show.assert_not_called()

    def test_computer_without_notifications_keeps_the_result(self) -> None:
        errors = io.StringIO()
        missing = FileNotFoundError("notify-send not found in PATH")
        show = patch("reelskit.integrations.notification.show", side_effect=missing)
        with show, contextlib.redirect_stderr(errors):
            self.assertEqual(_run(_ending(0)), 0)
        self.assertIn("the desktop notification was not shown: notify-send not found", errors.getvalue())

    def test_long_commands_have_the_option(self) -> None:
        for command in ("render", "batch", "export"):
            output = io.StringIO()
            with self.subTest(command), contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                main([command, "--help"])
            self.assertIn("--notify", output.getvalue())


def _run(handler: notify.Handler, wanted: bool = True) -> int:
    args = argparse.Namespace(command="render", project_dir=Path("demo"), notify=wanted)
    return notify.notified(handler)(args)


def _ending(code: int) -> notify.Handler:
    return lambda _: code


def _fail(_: argparse.Namespace) -> int:
    raise ValueError("no film")


def _stop(_: argparse.Namespace) -> int:
    raise KeyboardInterrupt
