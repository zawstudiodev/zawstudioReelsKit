from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.profiles import PLATFORMS
from reelskit.schema import SpecError, read_object
from reelskit.standards import MAX_DURATION_S, MIN_DURATION_S


@dataclass(frozen=True, slots=True)
class Question:
    key: str
    label: str
    question: str
    example: str


QUESTIONS = (
    Question("goal", "Goal", "What should the film achieve?", "ten new enquiries about weddings"),
    Question("viewer", "Viewer", "Who should watch it?", "couples who plan a wedding next year"),
    Question("message", "Main message", "What should they remember?", "we film the day without staging it"),
    Question("length", "Length (seconds)", "How long should it be, in seconds?", "30"),
    Question("platform", "Platform", "Where will you publish it?", "instagram"),
    Question("action", "Next action", "What should they do after it?", "send a message with the date"),
)
_KEYS = tuple(question.key for question in QUESTIONS)


def seconds(text: str) -> float:
    """Read a length such as ``30``, ``30 s`` or ``12,5``."""
    try:
        value = float(text.strip().lower().removesuffix("s").strip().replace(",", "."))
    except ValueError:
        value = 0.0
    if not MIN_DURATION_S <= value <= MAX_DURATION_S:
        raise ValueError(f"the length must be a number of seconds from {MIN_DURATION_S} to {MAX_DURATION_S}: {text}")
    return value


def answer(key: str, text: str) -> str:
    """Return one answer on one line, checked when it becomes a setting. An empty answer is allowed."""
    line = " ".join(text.split())
    if line and key == "length":
        seconds(line)
    if line and key == "platform":
        line = line.lower()
        if line not in PLATFORMS:
            raise ValueError(f"unknown platform {line}, choose one of: {', '.join(PLATFORMS)}")
    return line


def load_answers(path: Path) -> dict[str, str]:
    """Read the answers from a JSON file whose keys are the keys of the questions."""
    given = read_object(path)
    if unknown := [key for key in given if key not in _KEYS]:
        raise SpecError([f"{path.name}: unknown answers: {', '.join(unknown)}. Known are: {', '.join(_KEYS)}"])
    if wrong := [key for key, value in given.items() if not isinstance(value, str | int | float | None)]:
        raise SpecError([f"{path.name}: write each answer as a text or a number: {', '.join(wrong)}"])
    return {key: answer(key, "" if value is None else str(value)) for key, value in given.items()}


def brief_text(slug: str, answers: Mapping[str, str]) -> str:
    """Return ``brief.md`` with a line for every question, filled in or empty."""
    lines = [f"- {question.label}: {answers.get(question.key, '')}".rstrip() for question in QUESTIONS]
    rest = ["- Tone:", "- Footage and materials you already have:"]
    return "\n".join([f"# Brief: {slug}", "", *lines, *rest]) + "\n"
