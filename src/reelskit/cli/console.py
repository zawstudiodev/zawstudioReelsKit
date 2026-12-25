from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from reelskit.cli import json_output
from reelskit.schema import SpecError


def status(ok: bool, message: str) -> str:
    return f"{'[OK]' if ok else '[FAIL]'} {message}"


def _collected(level: json_output.Level, message: str) -> bool:
    """Add a message to the JSON object when the user asked for one."""
    report = json_output.active()
    if report is not None:
        report.add(level, message)
    return report is not None


def error(error: Exception) -> None:
    """Print an error. With ``--json`` every problem of a ``SpecError`` is a message of its own."""
    several = error.problems if isinstance(error, SpecError) else [str(error)]
    for message in several if json_output.active() else [str(error)]:
        failure(message)


def row(ok: bool, name: str, message: str) -> None:
    """Print the result of a check. A failure can hold any text and many lines, so its name decides the code."""
    text = f"{name}: {message}"
    if report := json_output.active():
        report.add("ok" if ok else "fail", text.strip(), None if ok else name)
    else:
        print(status(ok, text))


def success(message: str) -> None:
    if not _collected("ok", message):
        print(status(True, message))


def failure(message: str) -> None:
    if not _collected("fail", message):
        print(status(False, message), file=sys.stderr)


def warning(message: str) -> None:
    if not _collected("warn", message):
        print(f"[WARN] {message}", file=sys.stderr)


def show(text: str, /, **values: object) -> None:
    """Print a table or a list. With ``--json`` its values, when there are any, take the place of the text."""
    provide(**values)
    if json_output.active() is None or not values:
        print(text)


def provide(**values: object) -> None:
    """Give structured values to the ``data`` of ``--json``. Without the option it does nothing."""
    if report := json_output.active():
        report.add_data(values)


def wrote(path: Path) -> None:
    """Name a written file for ``--json`` when no message such as ``saved ...: <path>`` names it."""
    if report := json_output.active():
        report.add_file(str(path))


def table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [max(map(len, column)) for column in zip(headers, *rows, strict=True)]
    lines = [headers, ["-" * width for width in widths], *rows]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip() for line in lines
    )


def report(problems: Sequence[str], summary: str) -> int:
    """Print the problems, or the summary when there are none, and return the exit code."""
    for problem in problems:
        failure(problem)
    if not problems:
        success(summary)
    return 1 if problems else 0
