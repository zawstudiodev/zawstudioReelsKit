"""The short brief of a new film: its questions, the checked answers and the text of ``brief.md``."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from reelskit.delivery.profiles import PLATFORMS, pick
from reelskit.schema import SpecError, build, read_object
from reelskit.standards import MAX_DURATION_S, MIN_DURATION_S

type Answers = Mapping[str, str]

NO_ANSWERS: Answers = {}
OPEN_LINES = ("Tone", "Footage and materials you already have")
_LENGTH = re.compile(r"(\d+(?:[.,]\d+)?) ?(?:s|sec|seconds?)?", re.IGNORECASE)
_NOT_WRITTEN = {"Cc", "Cs"}


@dataclass(frozen=True, slots=True)
class Brief:
    """The answers in ``brief`` of ``reel.json``. No command reads them, they are for you and your agent."""

    goal: str = ""
    viewer: str = ""
    message: str = ""
    next: str = ""


@dataclass(frozen=True, slots=True)
class _AnswerFile(Brief):
    length: object = ""
    platform: str = ""


@dataclass(frozen=True, slots=True)
class Question:
    """One question about a film. ``name`` is its option and its field, ``line`` starts its line in ``brief.md``."""

    name: str
    line: str
    text: str
    example: str


QUESTIONS = (
    Question("goal", "Goal (reach / leads / portfolio)", "What is the goal of the film?", "reach, leads or portfolio"),
    Question("viewer", "Viewer", "Who is it for?", "people who open their first small office"),
    Question(
        "message",
        "Main idea in one sentence",
        "What is its main message, in one sentence?",
        "you can plan a small office in one day",
    ),
    Question("length", "Length (seconds)", "How many seconds should it last?", "30"),
    Question("platform", "Platform", "Where will you publish it?", f"instagram, from {', '.join(PLATFORMS)}"),
    Question("next", "What the viewer should do next", "What should the viewer do next?", "book a visit"),
)


def _one_line(text: str) -> str:
    """Join the lines of an answer and leave out control characters and halves of a character."""
    kept = (mark for mark in text if mark.isspace() or unicodedata.category(mark) not in _NOT_WRITTEN)
    return " ".join("".join(kept).split())


def _length(text: str) -> str:
    found = _LENGTH.fullmatch(text)
    seconds = float(found[1].replace(",", ".")) if found else 0
    if not MIN_DURATION_S <= seconds <= MAX_DURATION_S:
        raise ValueError(f"film length must be a number from {MIN_DURATION_S} to {MAX_DURATION_S} seconds")
    return f"{seconds:g}"


def _platform(text: str) -> str:
    return pick(PLATFORMS, text.lower(), "platform").name


_CHECKS = {"length": _length, "platform": _platform}


def checked(name: str, text: str) -> str:
    """Return the answer to one question, ready to write. An empty answer stays empty."""
    answer = _one_line(text)
    return _CHECKS.get(name, str)(answer) if answer else ""


def check(answers: Mapping[str, object], where: str = "") -> dict[str, str]:
    """Return the answers ready to write, or name every wrong one."""
    found: dict[str, str] = {}
    problems: list[str] = []
    for name, answer in answers.items():
        try:
            found[name] = checked(name, str(answer))
        except ValueError as error:
            problems.append(f"{where}{error}")
    if problems:
        raise SpecError(problems)
    return found


def load(path: Path) -> dict[str, str]:
    """Read the answers from a JSON file. Its fields have the names of the questions."""
    if not path.is_file():
        raise FileNotFoundError(f"no such file: {path}")
    return check(asdict(build(_AnswerFile, read_object(path), path.name)), f"{path.name}: ")


def document(slug: str, answers: Answers = NO_ANSWERS) -> str:
    """Return the text of ``brief.md``. A question without an answer keeps its empty line."""
    lines = [f"- {question.line}: {answers.get(question.name, '')}".rstrip() for question in QUESTIONS]
    return "\n".join([f"# Brief: {slug}", "", *lines, *(f"- {line}:" for line in OPEN_LINES), ""])


def reel_fields(answers: Answers) -> dict[str, object]:
    """Return the fields of ``reel.json`` that the answers decide."""
    found: dict[str, object] = {}
    if length := answers.get("length"):
        found["duration_s"] = int(length) if length.isdecimal() else float(length)
    if platform := answers.get("platform"):
        found["platform"] = platform
    if notes := {item.name: answers[item.name] for item in fields(Brief) if answers.get(item.name)}:
        found["brief"] = notes
    return found
