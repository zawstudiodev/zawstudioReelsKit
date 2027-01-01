"""Run every command of the installed kit in an empty folder. Each one has to work or to say what it needs.

Run it with the Python of the environment that holds the installed package, not with the sources of a clone.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterator

from reelskit.cli.app import build_parser

MISSING = "nothing-here"
TIMEOUT_S = 120
SECRETS = ("REELS_", "ANTHROPIC_", "OPENAI_", "PYTHONPATH")


def commands(parser: argparse.ArgumentParser, path: tuple[str, ...] = ()) -> Iterator[list[str]]:
    """Yield every command with a value that does not exist for each argument that it requires."""
    groups = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    for group in groups:
        for name, child in group.choices.items():
            yield from commands(child, (*path, name))
    if groups and groups[0].required:
        return
    yield [*path, *required_arguments(parser)]


def required_arguments(parser: argparse.ArgumentParser) -> list[str]:
    needed = [
        action
        for action in parser._actions
        if not isinstance(action, argparse._SubParsersAction)
        and (action.required if action.option_strings else action.nargs not in ("?", "*", argparse.REMAINDER))
    ]
    needed += [group._group_actions[0] for group in parser._mutually_exclusive_groups if group.required]
    words: list[str] = []
    for action in needed:
        words += action.option_strings[:1]
        if action.nargs == 0:
            continue
        number = "1" if action.type in (int, float) else MISSING
        value = str(next(iter(action.choices))) if action.choices else number
        words += [value] * (action.nargs if isinstance(action.nargs, int) else 1)
    return words


def problem(code: int, output: str) -> str:
    """Return why a finished command neither worked nor said what it needs, or nothing."""
    if "Traceback (most recent call last)" in output:
        return "it crashed"
    if code not in (0, 1, 2):
        return f"it ended with exit code {code}"
    return "it failed without a word" if code and not output.strip() else ""


def check(words: list[str], environment: dict[str, str]) -> str:
    with tempfile.TemporaryDirectory() as folder:
        try:
            done = subprocess.run(
                [sys.executable, "-I", "-m", "reelskit", *words],
                cwd=folder,
                env=environment,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return f"it did not end in {TIMEOUT_S} s"
    found = problem(done.returncode, done.stdout + done.stderr)
    return f"{found}\n{done.stdout}{done.stderr}" if found else ""


def main() -> int:
    environment = {name: value for name, value in os.environ.items() if not name.upper().startswith(SECRETS)}
    found = list(commands(build_parser()))
    failed = 0
    for words in found:
        if wrong := check(words, environment):
            failed += 1
            print(f"reels {' '.join(words)}: {wrong}", file=sys.stderr)
    print(f"{len(found) - failed} of {len(found)} commands work outside of a clone or say what they need")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
