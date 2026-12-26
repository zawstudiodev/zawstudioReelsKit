"""The questions of ``reels init --ask``, one after another in the terminal."""

from __future__ import annotations

import sys

from reelskit.cli import json_output
from reelskit.project import brief

_NOBODY = (
    "no project was created, because nobody can answer the questions here. Give the answers with "
    f"{', '.join(f'--{question.name}' for question in brief.QUESTIONS)} or in a JSON file with --brief"
)


def _somebody_answers() -> bool:
    streams = (sys.stdin, sys.stdout)
    return json_output.active() is None and all(stream is not None and stream.isatty() for stream in streams)


def _answer(question: brief.Question, place: str) -> str:
    """Ask one question again until its answer can be used or is empty."""
    print(f"\n{place} {question.text}\n    Example: {question.example}")
    while True:
        try:
            return brief.checked(question.name, input("    > "))
        except ValueError as error:
            print(f"    {error}")


def ask(given: brief.Answers) -> dict[str, str]:
    """Ask what the options do not answer. Without a terminal it is an error, so a script never waits for a person."""
    missing = [question for question in brief.QUESTIONS if not given.get(question.name)]
    if not missing:
        return dict(given)
    if not _somebody_answers():
        raise ValueError(_NOBODY)
    print("Answer in a few words, or press Enter to leave a question out.")
    try:
        answers = {
            question.name: _answer(question, f"{number}/{len(missing)}") for number, question in enumerate(missing, 1)
        }
    except EOFError:
        print()
        raise ValueError(_NOBODY) from None
    print()
    return {**given, **answers}
