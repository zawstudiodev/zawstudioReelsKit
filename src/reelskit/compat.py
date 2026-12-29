"""Standard library calls that early releases of the oldest supported Python do not have."""

import os
from pathlib import Path


def realpath_allow_missing(path: Path) -> str:
    """Like `os.path.realpath` with ``strict=os.path.ALLOW_MISSING``, which 3.13 releases before 3.13.4 lack.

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
