"""Facts about the files and commands that an agent left after a sample task. Code checks them, never a model."""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
TIME_OR_LIST_NUMBER = re.compile(r"\d+:\d\d(?:[.,]\d+)?|^\s*\d+\.\s", re.MULTILINE)
COMMAND_LIMIT_S = 120
type Fact = Mapping[str, Any]


class Answer(NamedTuple):
    passed: bool
    evidence: str


class Result(NamedTuple):
    text: str
    passed: bool
    evidence: str


@dataclass(frozen=True, slots=True)
class Work:
    """The folder of a finished run, the ``reels`` commands of the agent and what the task gave to it."""

    folder: Path
    commands: tuple[str, ...]
    task: str
    files: Mapping[str, Path]


def _read(work: Work, name: str) -> str:
    return (work.folder / name).read_text(encoding="utf-8-sig")


def _line(text: str) -> str:
    return " ".join(text.split())


def _exists(fact: Fact, work: Work) -> Answer:
    path = work.folder / fact["exists"]
    size = path.stat().st_size if path.is_file() else 0
    return Answer(size > 0, f"{fact['exists']} has {size} bytes")


def _same(fact: Fact, work: Work) -> Answer:
    name = fact["same"]
    same = (work.folder / name).read_bytes() == work.files[name].read_bytes()
    return Answer(same, f"{name} {'is as it was' if same else 'was changed'}")


def _find(fact: Fact, work: Work) -> Answer:
    found = re.search(fact["find"], _read(work, fact["in"]), re.MULTILINE)
    return Answer(found is not None, f"found: {_line(found[0])}" if found else f"not in {fact['in']}")


def _miss(fact: Fact, work: Work) -> Answer:
    found = re.search(fact["miss"], _read(work, fact["in"]), re.MULTILINE)
    return Answer(found is None, f"found: {_line(found[0])}" if found else f"not in {fact['in']}")


def _count(fact: Fact, work: Work) -> Answer:
    number = len(re.findall(fact["count"], _read(work, fact["in"]), re.MULTILINE))
    return Answer(fact["from"] <= number <= fact["to"], f"{number} in {fact['in']}")


def _values(text: str) -> set[str]:
    """Return the numbers of a text without their separators, so that ``1,500`` and ``1500`` are the same."""
    return {re.sub(r"[.,]", "", number) for number in NUMBER.findall(text)}


def _numbers(fact: Fact, work: Work) -> Answer:
    """Compare the numbers of a file with the task and its files. Times such as 0:03 and list numbers do not count."""
    texts = [path.read_text(encoding="utf-8", errors="ignore") for path in work.files.values()]
    known = _values(" ".join([work.task, *texts, *fact.get("also", [])]))
    invented = sorted(_values(TIME_OR_LIST_NUMBER.sub(" ", _read(work, fact["numbers"]))) - known)
    return Answer(not invented, f"not in the task: {', '.join(invented)}" if invented else "all are in the task")


def _used(fact: Fact, work: Work) -> Answer:
    found = next((command for command in work.commands if re.match(fact["used"], command)), None)
    return Answer(found is not None, f"used: reels {found}" if found else f"{len(work.commands)} other commands")


def _unused(fact: Fact, work: Work) -> Answer:
    found = next((command for command in work.commands if re.match(fact["unused"], command)), None)
    return Answer(found is None, f"used: reels {found}" if found else "not used")


def _passes(fact: Fact, work: Work) -> Answer:
    """Run a ``reels`` command in the folder. It must end well, and without the text in ``without``."""
    done = subprocess.run(
        [sys.executable, "-m", "reelskit", *fact["passes"].split()],
        cwd=work.folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=COMMAND_LIMIT_S,
    )
    output = f"{done.stdout}\n{done.stderr}".strip()
    unwanted = [line for line in output.splitlines() if "[FAIL]" in line or fact.get("without", "[FAIL]") in line]
    passed = done.returncode == 0 and not unwanted
    return Answer(passed, "" if passed else (unwanted or output.splitlines() or [f"code {done.returncode}"])[0])


KINDS: dict[str, Callable[[Fact, Work], Answer]] = {
    "exists": _exists,
    "same": _same,
    "find": _find,
    "miss": _miss,
    "count": _count,
    "numbers": _numbers,
    "used": _used,
    "unused": _unused,
    "passes": _passes,
}


def kind(fact: Fact) -> str:
    found = [name for name in KINDS if name in fact]
    if len(found) != 1 or not str(fact.get("text", "")).strip():
        raise ValueError(f"a fact needs a text and exactly one of {', '.join(KINDS)}: {dict(fact)}")
    return found[0]


def check(fact: Fact, work: Work) -> Result:
    """A fact about a file that the agent did not leave, or that is not a text, is not true."""
    try:
        answer = KINDS[kind(fact)](fact, work)
    except FileNotFoundError as error:
        answer = Answer(False, f"there is no {Path(error.filename or '').name}")
    except (UnicodeDecodeError, subprocess.TimeoutExpired) as error:
        answer = Answer(False, str(error))
    return Result(fact["text"], *answer)
