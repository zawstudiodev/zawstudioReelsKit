"""The commands that install a missing part, for ``reels doctor --fix``. Nothing here asks a question."""

from __future__ import annotations

import importlib.util
import shlex
import shutil
import subprocess
import sys

from reelskit import packaged
from reelskit.doctor import FFMPEG_FIX
from reelskit.motion.camera import CHROMIUM_FIX
from reelskit.motion.render import packages_fix

PARTS = ("ffmpeg", "packages", "chromium")
WINGET_YES = ("--accept-source-agreements", "--accept-package-agreements", "--disable-interactivity")
YES = {"winget": WINGET_YES, "apt": ("-y",)}
WINGET_HAS_IT = (0x8A15002B, 0x8A150061)
OTHER_WAYS = {
    "winget": "Install App Installer from the Microsoft Store",
    "brew": "Install Homebrew from https://brew.sh",
    "apt": "Install ffmpeg with the package manager of your system",
    "uv": "Install pip or uv for the Python that runs reels",
}


class InstallError(RuntimeError):
    """Raised when a command failed. The commands after it do not start."""


def _packages_command() -> list[str]:
    """Install into the Python that runs the kit, because Windows cannot replace a tool while it works.

    ``uvx`` runs the kit from its cache, which nobody may change. An environment made by uv has no pip.
    """
    fix = shlex.split(packages_fix())
    manager = packaged.manager()
    if manager == "uvx":
        return fix
    names = [f"{packaged.NAME}[motion]"] if manager else fix[4:]
    if importlib.util.find_spec("pip") is None:
        return ["uv", "pip", "install", "--python", sys.executable, *names]
    return [sys.executable, "-m", "pip", "install", *names]


def commands(part: str, system: str) -> list[list[str]]:
    """Return the commands that install one of ``PARTS``, in their order."""
    if part == "packages":
        return [_packages_command()]
    if part == "chromium":
        return [[sys.executable, "-m", *shlex.split(CHROMIUM_FIX[system])]]
    found = [shlex.split(command) for command in FFMPEG_FIX[system].split(" && ")]
    if shutil.which("sudo") is None:
        return [command[command[0] == "sudo" :] for command in found]
    return found


def _program(command: list[str]) -> str:
    return command[command[0] == "sudo"]


def unattended(command: list[str]) -> list[str]:
    """Answer the questions of the installer itself, because with ``--yes`` nobody is there for them."""
    return [*command, *YES.get(_program(command), ())] if "install" in command else command


def as_text(command: list[str]) -> str:
    return subprocess.list2cmdline(command) if sys.platform == "win32" else shlex.join(command)


def missing_installer(command: list[str]) -> str:
    """Return the program that this computer does not have for a command, or an empty text."""
    program = _program(command)
    return "" if shutil.which(program) else program


def run(command: list[str]) -> None:
    """Run a command that the user agreed to. It writes to the terminal and can ask questions of its own.

    winget has a code of its own for a program that is already there, which this terminal may not find yet.
    """
    program = shutil.which(command[0]) or command[0]
    code = subprocess.run([program, *command[1:]], check=False).returncode
    if code != 0 and not (command[0] == "winget" and code in WINGET_HAS_IT):
        raise InstallError(f"this command ended with code {code}, so no other command was started: {as_text(command)}")
