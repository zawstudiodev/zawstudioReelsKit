import argparse
import unittest

from support import load_script

outside_clone = load_script("outside_clone")


class OutsideCloneTests(unittest.TestCase):
    def test_every_command_and_required_argument_is_listed(self) -> None:
        parser = argparse.ArgumentParser()
        commands = parser.add_subparsers(required=True)
        series = commands.add_parser("series").add_subparsers(required=True)
        plan = series.add_parser("plan")
        plan.add_argument("name")
        plan.add_argument("extra", nargs="?")
        one = commands.add_parser("qr").add_mutually_exclusive_group(required=True)
        one.add_argument("--ending", action="store_true")
        cover = commands.add_parser("cover")
        cover.add_argument("--at", required=True, type=float)
        cover.add_argument("--shell", required=True, choices=("bash", "fish"))
        self.assertEqual(
            list(outside_clone.commands(parser)),
            [["series", "plan", "nothing-here"], ["qr", "--ending"], ["cover", "--at", "1", "--shell", "bash"]],
        )

    def test_a_crash_and_a_silent_failure_are_problems_and_an_advice_is_not(self) -> None:
        self.assertEqual(outside_clone.problem(2, "[FAIL] no such project: x"), "")
        self.assertEqual(outside_clone.problem(0, ""), "")
        self.assertEqual(outside_clone.problem(1, "Traceback (most recent call last):\n..."), "it crashed")
        self.assertEqual(outside_clone.problem(1, "  \n"), "it failed without a word")
        self.assertEqual(outside_clone.problem(139, "text"), "it ended with exit code 139")


if __name__ == "__main__":
    unittest.main()
