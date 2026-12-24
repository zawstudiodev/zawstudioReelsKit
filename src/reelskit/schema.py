from __future__ import annotations

import json
from dataclasses import MISSING, fields, is_dataclass
from pathlib import Path
from types import NoneType, UnionType
from typing import Any, cast, get_args, get_origin, get_type_hints

NUMBER_LIMIT = 1e15
_EXPECTED = {str: "text", int: "a whole number", float: "a number", bool: "true or false"}


class SpecError(ValueError):
    """Every problem found in one project file."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def read_object(path: Path) -> dict[str, Any]:
    """Read a JSON object, also from a file saved with a UTF-8 BOM, as Windows PowerShell 5.1 does."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        raise SpecError([f"{path.name}: is not saved as UTF-8, save it again with the UTF-8 encoding"]) from None
    except ValueError as error:
        raise SpecError([f"{path.name}: invalid JSON: {error}"]) from None
    if not isinstance(data, dict):
        raise SpecError([f"{path.name}: must hold a JSON object"])
    return data


def _scalar(kind: type, raw: object) -> str | int | float | bool | None:
    """Return the value in the wanted type, or None when it does not fit. NaN and infinity never fit."""
    if kind in (str, bool):
        return raw if isinstance(raw, kind) else None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not abs(raw) < NUMBER_LIMIT:
        return None
    if kind is float:
        return float(raw)
    return int(raw) if raw == int(raw) else None


def _items(kinds: tuple[Any, ...], raw: object, where: str, problems: list[str]) -> tuple[Any, ...]:
    if not isinstance(raw, list):
        problems.append(f"{where} must be a list")
        return ()
    if kinds[-1] is Ellipsis:
        kinds = kinds[:1] * len(raw)
    if len(raw) != len(kinds):
        problems.append(f"{where} must have {len(kinds)} values")
        return ()
    pairs = zip(kinds, raw, strict=True)
    return tuple(_value(kind, item, f"{where} item {index}", problems) for index, (kind, item) in enumerate(pairs, 1))


def _value(kind: Any, raw: object, where: str, problems: list[str]) -> Any:
    if isinstance(kind, UnionType):
        inner = next(option for option in get_args(kind) if option is not NoneType)
        return None if raw is None else _value(inner, raw, where, problems)
    if get_origin(kind) is tuple:
        return _items(get_args(kind), raw, where, problems)
    if is_dataclass(kind):
        return _object(cast("type", kind), raw, where, problems)
    value = _scalar(kind, raw)
    if value is None:
        problems.append(f"{where} must be {_EXPECTED[kind]}")
    return value


def _object(cls: type, raw: object, where: str, problems: list[str]) -> Any:
    if not isinstance(raw, dict):
        problems.append(f"{where} must be an object")
        return None
    found: list[str] = []
    hints = get_type_hints(cls)
    required = [item.name for item in fields(cls) if item.default is MISSING and item.default_factory is MISSING]
    if unknown := sorted(set(raw) - set(hints)):
        found.append(f"{where}: unknown fields: {', '.join(unknown)}")
    if missing := sorted(set(required) - set(raw)):
        found.append(f"{where}: missing fields: {', '.join(missing)}")
    values = {name: _value(hints[name], raw[name], f"{where}: {name}", found) for name in hints if name in raw}
    if not found:
        try:
            return cls(**values)
        except ValueError as error:
            found.append(f"{where}: {error}")
    problems += found
    return None


def build[T](cls: type[T], raw: object, where: str) -> T:
    """Create a dataclass from JSON values and report every wrong field with its place in the file."""
    problems: list[str] = []
    result = _object(cls, raw, where, problems)
    if problems:
        raise SpecError(problems)
    return cast("T", result)
