"""Standard library calls that the oldest supported Python does not have yet."""

import itertools
import ntpath
import os
from collections.abc import Iterable, Iterator
from pathlib import Path

_DEVICES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"{port}{number}" for port in ("COM", "LPT") for number in "123456789\xb9\xb2\xb3"}
)
_FORBIDDEN = frozenset({chr(code) for code in range(32)} | set('"*:<>?|/\\'))


def batched[T](values: Iterable[T], size: int) -> Iterator[tuple[T, ...]]:
    """Like `itertools.batched` with `strict=True`: an incomplete last batch is an error."""
    for batch in itertools.batched(values, size):
        if len(batch) != size:
            raise ValueError("batched(): incomplete batch")
        yield batch


def is_reserved_path(path: str) -> bool:
    """Like `ntpath.isreserved`: whether Windows refuses a part of the path as a file name."""
    parts = ntpath.splitroot(path)[2].replace("/", "\\").split("\\")
    return any(_is_reserved_name(part) for part in parts)


def realpath_allow_missing(path: Path) -> str:
    """Like `os.path.realpath` with ``strict=os.path.ALLOW_MISSING``, which early 3.12 and 3.13 releases lack.

    A link that leads nowhere is an error here, so a doubtful path stays closed.
    """
    mode = getattr(os.path, "ALLOW_MISSING", None)
    if mode is not None:
        return os.path.realpath(path, strict=mode)
    head, missing = path.absolute(), list[str]()
    while True:
        try:
            return os.path.join(os.path.realpath(head, strict=True), *reversed(missing))
        except FileNotFoundError:
            if os.path.lexists(head) or head.parent == head:
                raise
            missing.append(head.name)
            head = head.parent


def _is_reserved_name(name: str) -> bool:
    if name.endswith((".", " ")):
        return name not in (".", "..")
    return bool(_FORBIDDEN.intersection(name)) or name.partition(".")[0].rstrip(" ").upper() in _DEVICES
