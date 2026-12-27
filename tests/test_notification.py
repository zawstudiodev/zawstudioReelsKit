from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from reelskit.integrations import notification


class CommandTests(unittest.TestCase):
    def test_each_system_uses_its_own_tool(self) -> None:
        for system, program in (("win32", "powershell"), ("darwin", "osascript"), ("linux", "notify-send")):
            with self.subTest(system), patch("sys.platform", system):
                self.assertEqual(notification.command("title", "message")[0], program)

    def test_texts_are_never_part_of_a_script(self) -> None:
        text = "'; Remove-Item x; \""
        for system in ("win32", "darwin", "linux"):
            with self.subTest(system), patch("sys.platform", system):
                parts = notification.command("title", text)
            self.assertEqual([part for part in parts if text in part and part != text], [])


class ShowTests(unittest.TestCase):
    def test_missing_tool(self) -> None:
        with (
            patch("shutil.which", return_value=None),
            self.assertRaisesRegex(OSError, "not found in PATH"),
        ):
            notification.show("title", "message")

    def test_texts_go_to_the_tool(self) -> None:
        with patch("shutil.which", return_value="tool"), patch("subprocess.run") as run:
            notification.show("title", "message")
        environment = run.call_args.kwargs["env"]
        self.assertEqual(environment["REELS_NOTIFY_TITLE"], "title")
        self.assertEqual(environment["REELS_NOTIFY_MESSAGE"], "message")

    def test_failed_tool(self) -> None:
        failed = subprocess.CalledProcessError(1, "tool")
        run = patch("subprocess.run", side_effect=failed)
        with patch("shutil.which", return_value="tool"), run, self.assertRaisesRegex(OSError, "failed"):
            notification.show("title", "message")
