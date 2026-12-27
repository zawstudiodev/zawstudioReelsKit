"""Show a desktop notification with the tool that the system already has."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

TIMEOUT_S = 30

# The texts come from environment variables, so no character of a folder name can become a part of the script.
_WINDOWS = """
$ErrorActionPreference = 'Stop'
$manager = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$toast = $manager::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$texts = $toast.GetElementsByTagName('text')
$null = $texts.Item(0).AppendChild($toast.CreateTextNode($env:REELS_NOTIFY_TITLE))
$null = $texts.Item(1).AppendChild($toast.CreateTextNode($env:REELS_NOTIFY_MESSAGE))
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
$manager::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($toast))
"""
_MACOS = ("on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run")


def command(title: str, message: str) -> list[str]:
    """Return the command that shows a notification on this system."""
    if sys.platform == "win32":
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS]
    if sys.platform == "darwin":
        return ["osascript", *(part for line in _MACOS for part in ("-e", line)), title, message]
    return ["notify-send", "--", title, message]


def show(title: str, message: str) -> None:
    """Show a notification. Raise ``OSError`` when this computer cannot show it."""
    program, *options = command(title, message)
    found = shutil.which(program)
    if not found:
        raise FileNotFoundError(f"{program} not found in PATH")
    texts = {"REELS_NOTIFY_TITLE": title, "REELS_NOTIFY_MESSAGE": message}
    try:
        subprocess.run(
            [found, *options], env={**os.environ, **texts}, capture_output=True, timeout=TIMEOUT_S, check=True
        )
    except subprocess.SubprocessError as error:
        raise OSError(f"{program} failed") from error
