from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

MIN_TOKEN_LENGTH = 16
_NAME = re.compile(r"^[a-z][a-z0-9-]*$")


class TokenError(RuntimeError):
    """Missing or invalid token. Messages never contain the token value."""


@dataclass(frozen=True, slots=True)
class Token:
    name: str
    value: str = field(repr=False)


def env_var_for(name: str) -> str:
    if not _NAME.match(name):
        raise ValueError("a token name starts with a letter and uses lowercase letters, digits and hyphens")
    return f"REELS_{name.upper().replace('-', '_')}_TOKEN"


def load_token(name: str, environ: Mapping[str, str] = os.environ) -> Token:
    variable = env_var_for(name)
    value = environ.get(variable, "").strip()
    if not value:
        raise TokenError(f"missing token. Set the environment variable {variable}. Never store tokens in files.")
    if len(value) < MIN_TOKEN_LENGTH:
        raise TokenError(f"the token in {variable} is too short (minimum {MIN_TOKEN_LENGTH} characters)")
    return Token(name=name, value=value)


def redact(text: str, tokens: Iterable[Token]) -> str:
    """Replace token values so the text is safe to log."""
    for token in tokens:
        text = text.replace(token.value, f"<{token.name}:hidden>")
    return text
