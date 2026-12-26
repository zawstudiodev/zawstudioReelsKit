"""Changes one field of a JSON file that a person writes and keeps the rest of the text as it is."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

_BETWEEN = re.compile(r"[\s,:]*")


@dataclass(frozen=True, slots=True)
class _Field:
    """One outer field of an object, with the places in the text where it starts and where its value is."""

    name: str
    start: int
    value: int
    end: int


def _next(text: str, place: int) -> int:
    between = _BETWEEN.match(text, place)
    return between.end() if between else place


def _fields(text: str) -> Iterator[_Field]:
    """Read the outer fields of an object that is valid JSON."""
    read = json.JSONDecoder().raw_decode
    start = _next(text, text.index("{") + 1)
    while text[start] != "}":
        name, end = read(text, start)
        value = _next(text, end)
        _, end = read(text, value)
        yield _Field(name, start, value, end)
        start = _next(text, end)


def _indent(text: str, field: _Field) -> str:
    before = text[text.rfind("\n", 0, field.start) + 1 : field.start]
    return before if before.isspace() else "  "


def set_list(text: str, name: str, items: Sequence[dict[str, object]]) -> str:
    """Return the text of an object with fields and a new list in ``name``, one item in a line.

    The list replaces the old one, or comes last when the object has none.
    """
    fields = list(_fields(text))
    indent, last = _indent(text, fields[0]), fields[-1].end
    rows = ",\n".join(f"{indent * 2}{json.dumps(item, ensure_ascii=False)}" for item in items)
    value = f"[\n{rows}\n{indent}]"
    old = next((field for field in fields if field.name == name), None)
    start, end = (old.value, old.end) if old else (last, last)
    new = value if old else f",\n{indent}{json.dumps(name)}: {value}"
    if "\r\n" in text:
        new = new.replace("\n", "\r\n")
    return f"{text[:start]}{new}{text[end:]}"
