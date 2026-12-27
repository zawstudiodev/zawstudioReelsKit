from __future__ import annotations

import argparse
import math

type Commands = argparse._SubParsersAction[argparse.ArgumentParser]


def interval(text: str) -> float:
    """Argument type for a time between two moments, with or without the unit: ``2`` or ``0.5s``."""
    try:
        value = float(text.removesuffix("s"))
    except ValueError:
        value = 0
    if not 0 < value < math.inf:
        raise argparse.ArgumentTypeError(f"must be a number of seconds above 0, such as 1s, not '{text}'")
    return value


def positive(text: str) -> int:
    """Argument type for counts."""
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be a whole number, 1 or more, not '{text}'")
    return value


def port(text: str) -> int:
    """Argument type for a TCP port; 0 asks the system for a free one."""
    try:
        value = int(text)
    except ValueError:
        value = -1
    if not 0 <= value <= 65535:
        raise argparse.ArgumentTypeError(f"must be a whole number from 0 to 65535, not '{text}'")
    return value
