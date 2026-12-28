"""The ``--quiet`` option: only warnings and errors, on standard error, for every command."""

from __future__ import annotations

import contextlib
import io
import sys
from collections.abc import Callable

OPTION = "--quiet"
SHORTEST = len("--qui")
"""A shorter text could also mean ``--quality``."""
KEPT = ("[WARN]", "[FAIL]")


class _Problems(io.TextIOBase):
    """Stand-in for standard output that drops all text but warnings, errors and their indented lines."""

    def __init__(self) -> None:
        self._line = ""
        self._kept = False

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        *lines, self._line = (self._line + text).split("\n")
        for line in lines:
            self._take(line)
        return len(text)

    def close(self) -> None:
        if self._line:
            self._take(self._line)
            self._line = ""
        super().close()

    def _take(self, line: str) -> None:
        self._kept = line.startswith(KEPT) or (self._kept and line.startswith((" ", "\t")))
        if self._kept:
            print(line, file=sys.stderr)


_active = False


def active() -> bool:
    """Tell whether the running command shows only warnings and errors."""
    return _active


def run(command: Callable[[], int]) -> int:
    """Run a command without its normal output."""
    global _active
    _active = True
    try:
        with contextlib.closing(_Problems()) as output, contextlib.redirect_stdout(output):
            return command()
    finally:
        _active = False
