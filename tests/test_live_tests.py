import argparse
import re
import unittest
from pathlib import Path

from support import load_script

live_tests = load_script("live_tests")

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "live-tests.yml"


class Sample(unittest.TestCase):
    def one(self) -> None: ...

    def two(self) -> None: ...

    def three(self) -> None: ...

    def four(self) -> None: ...

    def five(self) -> None: ...


NAMES = ["one", "two", "three", "four", "five"]


def nested() -> unittest.TestSuite:
    first = unittest.TestSuite(Sample(name) for name in NAMES[:2])
    second = unittest.TestSuite([unittest.TestSuite(Sample(name) for name in NAMES[2:])])
    return unittest.TestSuite([first, second])


def names(suite: unittest.TestSuite) -> list[str]:
    return [test.id().rpartition(".")[2] for test in live_tests.single_tests(suite)]


class LivePartTests(unittest.TestCase):
    def test_every_test_is_in_exactly_one_part(self) -> None:
        for count in (1, 2, 3, 7):
            with self.subTest(count=count):
                parts = [names(live_tests.choose(nested(), number, count)) for number in range(1, count + 1)]
                self.assertEqual(sorted(name for part in parts for name in part), sorted(NAMES))

    def test_part_keeps_the_order_of_the_file(self) -> None:
        self.assertEqual(names(live_tests.choose(nested(), 1, 2)), ["one", "three", "five"])
        self.assertEqual(names(live_tests.choose(nested(), 2, 2)), ["two", "four"])

    def test_part_is_read_from_the_command(self) -> None:
        self.assertEqual(live_tests.part("2/3"), (2, 3))

    def test_part_that_does_not_exist_is_refused(self) -> None:
        for value in ("0/2", "3/2", "1/0", "1", "-1/2", "1/2/3", ""):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                live_tests.part(value)

    def test_workflow_runs_every_part(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        listed = re.search(r"^ +part: \[([\d, ]+)\]$", text, re.M)
        count = re.search(r'live_tests\.py --part "\$\{PART\}/(\d+)"', text)
        assert listed and count
        self.assertEqual([int(number) for number in listed[1].split(",")], list(range(1, int(count[1]) + 1)))


if __name__ == "__main__":
    unittest.main()
