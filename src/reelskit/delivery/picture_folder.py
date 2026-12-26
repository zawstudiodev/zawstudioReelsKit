from __future__ import annotations

import shutil
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from reelskit.delivery.output import patiently


def _require_replaceable(folder: Path, patterns: Sequence[str]) -> None:
    """Refuse a folder with anything that an earlier render did not write, because the old folder is deleted."""
    if not folder.is_dir():
        raise ValueError(f"cannot save pictures to {folder}, it is a file: choose another --out")
    own = {file.name for pattern in patterns for file in folder.glob(pattern)}
    foreign = sorted({file.name for file in folder.iterdir()} - own)
    if foreign:
        raise ValueError(f"cannot replace {folder}, it holds other files such as {foreign[0]}: choose another --out")


@contextmanager
def replacing_folder(out: Path, *patterns: str) -> Iterator[Path]:
    """Yield a hidden folder next to ``out`` and put it in place of ``out`` only when the work ends well."""
    final = out.resolve()
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists():
        _require_replaceable(final, patterns)
    mark = uuid4().hex[:8]
    unfinished, old = (final.with_name(f".{final.name}-{mark}{part}") for part in ("", "-old"))
    unfinished.mkdir()
    try:
        yield unfinished
        if final.exists():
            patiently(lambda: final.rename(old))
        patiently(lambda: unfinished.rename(final))
    finally:
        if old.exists() and not final.exists():
            old.rename(final)
        for folder in (unfinished, old):
            shutil.rmtree(folder, ignore_errors=True)
