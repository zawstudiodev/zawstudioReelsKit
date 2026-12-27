"""Completion of commands, options, their values and projects in four shells.

The script holds a table of everything that the parser knows, so an answer never starts Python. A line of the table is
``place|word|help``. A place is a command, ``reels render``, one of its options, ``reels render --fps``, or the number
of an argument, ``reels render 1``. A word in angle brackets stands for something that is not a fixed word.
"""

from __future__ import annotations

import argparse
import codecs
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands

type Row = tuple[str, str, str]

PROJECT, PATH, TEXT, MANY = "<project>", "<path>", "<text>", "<many>"
MANY_ARGUMENTS = 9
"""Places in the table for an argument that takes several values."""
SCRIPTS = Path(__file__).parent / "shells"
SHELLS: dict[str, tuple[str, Callable[[str], str]]] = {
    "bash": ("reels.bash", lambda text: "'" + text.replace("'", r"'\''") + "'"),
    "zsh": ("reels.zsh", lambda text: "'" + text.replace("'", r"'\''") + "'"),
    "fish": ("reels.fish", lambda text: "    '" + text.replace("\\", r"\\").replace("'", r"\'") + "' \\"),
    "powershell": ("reels.ps1", lambda text: "'" + text.replace("'", "''") + "'"),
}
"""File with the code for a shell, and how that shell writes one line of the table."""


def _values(action: argparse.Action) -> list[str]:
    """Return what can follow an option or stand in the place of an argument."""
    if action.choices is not None:
        return [str(choice) for choice in action.choices]
    if action.type is not Path:
        return [TEXT]
    about_project = not action.option_strings and "project" in f"{action.dest} {action.help}"
    return [PROJECT, PATH] if about_project else [PATH]


def _help(action: argparse.Action) -> str:
    return " ".join(((action.help or "") % vars(action)).split())


def _option_rows(place: str, action: argparse.Action) -> Iterator[Row]:
    for name in action.option_strings:
        yield place, name, _help(action)
        if action.nargs != 0:
            many = [] if action.nargs in (None, 1, "?") else [MANY]
            yield from ((f"{place} {name}", value, "") for value in many + _values(action))


def _rows(parser: argparse.ArgumentParser, place: str) -> Iterator[Row]:
    position = 1
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            about = {choice.dest: _help(choice) for choice in action._choices_actions}
            for name, command in action.choices.items():
                yield place, name, about.get(name, "")
                yield from _rows(command, f"{place} {name}")
        elif action.option_strings:
            yield from _option_rows(place, action)
        else:
            count = 1 if action.nargs in (None, "?") else MANY_ARGUMENTS
            numbers = range(position, position + count)
            yield from ((f"{place} {number}", value, "") for number in numbers for value in _values(action))
            position += count


def build_script(parser: argparse.ArgumentParser, shell: str) -> str:
    """Return the script for a shell, in plain ASCII, because PowerShell reads other characters of a program wrong."""
    file, quote = SHELLS[shell]
    lines = [quote("|".join(row).encode("ascii", "replace").decode()) for row in _rows(parser, parser.prog)]
    if shell == "fish":
        lines[-1] = lines[-1].removesuffix(" \\")
    return (SCRIPTS / file).read_text(encoding="utf-8").replace("@TABLE@", "\n".join(lines))


def _completion(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Print or install the script. Its lines end with ``\\n`` also on Windows, bash does not accept anything else."""
    if args.install:
        return _install(parser, args.install, args.yes)
    if args.yes:
        raise ValueError("--yes works only with --install")
    script = build_script(parser, args.shell)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")
    console.show(script.rstrip("\n"), script=script)
    return 0


POWERSHELLS = ("powershell", "pwsh")
"""Windows PowerShell and PowerShell 7 each load a profile of their own."""
_MARKS = ((codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))


def _profiles() -> list[Path]:
    """Ask every PowerShell of this computer which file it loads when it starts."""
    question = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $PROFILE"
    found: list[Path] = []
    for program in filter(None, map(shutil.which, POWERSHELLS)):
        command = [program, "-NoProfile", "-NonInteractive", "-Command", question]
        answer = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        if answer.returncode == 0 and (path := answer.stdout.strip()) and Path(path) not in found:
            found.append(Path(path))
    if not found:
        raise RuntimeError("cannot ask PowerShell for its profile, so nothing was changed")
    return found


def _places(shell: str) -> tuple[Path, str, list[Path]]:
    """Return the file for the script, the line that loads it and the files that need this line."""
    home = Path.home()
    if shell == "fish":
        config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
        return config / "fish" / "completions" / "reels.fish", "", []
    if shell == "powershell":
        return home / "reels-completion.ps1", '. "$HOME/reels-completion.ps1"', _profiles()
    name = f".reels-completion.{shell}"
    folder = Path(os.environ.get("ZDOTDIR") or home) if shell == "zsh" else home
    return home / name, f"source ~/{name}", [folder / f".{shell}rc"]


def _text_of(file: Path) -> tuple[str, str]:
    """Return the text of a start file and its encoding. Windows PowerShell often saves a profile as UTF-16."""
    data = file.read_bytes() if file.exists() else b""
    encoding = next((name for mark, name in _MARKS if data.startswith(mark)), "utf-8")
    return data.decode(encoding, "replace").removeprefix("\ufeff"), encoding


def _add_line(file: Path, line: str) -> None:
    text, encoding = _text_of(file)
    gap = "" if not text or text.endswith("\n") else "\n"
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("ab") as end:
        end.write(f"{gap}{line}\n".encode(encoding))


def _install(parser: argparse.ArgumentParser, shell: str, agreed: bool) -> int:
    script, line, starts = _places(shell)
    missing = [file for file in starts if line not in map(str.strip, _text_of(file)[0].splitlines())]
    console.show(f"will write the completion script to {script}")
    for file in missing:
        console.show(f"will add the line {line!r} to {file}")
    if not agreed and not console.confirmed("Change these files?", "nothing was changed"):
        console.show("Nothing was changed.")
        return 1
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(build_script(parser, shell), encoding="utf-8", newline="\n")
    console.success(f"completion script saved: {script}")
    for file in starts:
        if file in missing:
            _add_line(file, line)
            console.success(f"line added to: {file}")
        else:
            console.success(f"already loads the script: {file}")
    console.show("Open a new window to complete commands with Tab.")
    return 0


def register(commands: Commands, parser: argparse.ArgumentParser) -> None:
    """Add the command. It needs the parser of the whole program, which has no other way to reach it."""
    completion = commands.add_parser("completion", help="print a script that completes reels commands with Tab")
    target = completion.add_mutually_exclusive_group(required=True)
    target.add_argument("shell", nargs="?", choices=tuple(SHELLS), help="shell that loads the script")
    target.add_argument(
        "--install", choices=tuple(SHELLS), metavar="SHELL", help="put the script in place for this shell, asks first"
    )
    completion.add_argument("--yes", action="store_true", help="install without a question")
    completion.set_defaults(handler=partial(_completion, parser))
