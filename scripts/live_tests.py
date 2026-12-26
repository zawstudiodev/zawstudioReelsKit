"""Run the live tests, or one part of them, so that several machines can share the work.

python scripts/live_tests.py --part 1/2
"""

from __future__ import annotations

import argparse
import re
import unittest
from collections.abc import Iterator
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1] / "tests"
PART = re.compile(r"([1-9]\d*)/([1-9]\d*)")


def part(value: str) -> tuple[int, int]:
    found = PART.fullmatch(value)
    if not found or int(found[1]) > int(found[2]):
        raise argparse.ArgumentTypeError(f"{value!r} is not a part, write for example 1/2")
    return int(found[1]), int(found[2])


def single_tests(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from single_tests(item)
        else:
            yield item


def choose(suite: unittest.TestSuite, number: int, count: int) -> unittest.TestSuite:
    """Every count-th test, in the order of the files, so that long and short tests mix."""
    return unittest.TestSuite(list(single_tests(suite))[number - 1 :: count])


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the live tests or one part of them.")
    parser.add_argument("--part", type=part, default=(1, 1), metavar="N/M", help="part N of M, for example 1/2")
    number, count = parser.parse_args(arguments).part
    suite = choose(unittest.defaultTestLoader.discover(str(TESTS), "live_*.py"), number, count)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.testsRun and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
