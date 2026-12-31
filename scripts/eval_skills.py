"""Run the sample tasks of the skills with an agent of your choice. Nothing runs without your command and your yes."""

from __future__ import annotations

import argparse
import math
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from reelskit.agents import evals  # noqa: E402
from reelskit.standards import EVAL_RUNS  # noqa: E402


def _command(text: str) -> list[str]:
    parts = shlex.split(text)
    if not parts:
        raise ValueError("--agent is empty")
    return [shutil.which(parts[0]) or parts[0], *parts[1:]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", nargs="?", help="folder name of one skill (default: all with tasks)")
    parser.add_argument("--agent", help='command that reads a task on standard input, for example "claude -p"')
    parser.add_argument("--runs", type=int, default=EVAL_RUNS, help=f"runs of each task (default: {EVAL_RUNS})")
    parser.add_argument("--cost-per-run", type=float, help="what one run costs you, needed with --agent")
    parser.add_argument("--yes", action="store_true", help="start without a question")
    parser.add_argument("--check", type=Path, metavar="FOLDER", help="check the result of one task, without a model")
    parser.add_argument("--task", help="name of the task for --check")
    args = parser.parse_args(argv)
    try:
        if args.runs < 1:
            raise ValueError("--runs must be 1 or more")
        if args.cost_per_run is not None and not 0 <= args.cost_per_run < math.inf:
            raise ValueError("--cost-per-run must be 0 or more")
        if args.agent and not args.check and args.cost_per_run is None:
            raise ValueError("give --cost-per-run, so the cost is shown before the start (0 for a free model)")
        tasks = evals.load(ROOT, args.skill)
        if args.check:
            chosen = [task for task in tasks if task.name == args.task]
            if not args.skill or not chosen:
                raise ValueError(f"name the skill and --task, one of: {', '.join(task.name for task in tasks)}")
            failed = evals.failed_facts(chosen[0], args.check)
            for fact in failed:
                print(f"[FAIL] {fact.kind} {fact.file} {fact.text}".rstrip())
            print(f"{len(chosen[0].facts) - len(failed)} of {len(chosen[0].facts)} facts are true")
            return 1 if failed else 0
        print(evals.plan(ROOT, tasks, args.runs, args.cost_per_run))
        if not args.agent:
            print("Nothing was run. Name the agent with --agent to start.")
            return 0
        command = _command(args.agent)
        if not args.yes and input("Start and pay for these calls? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing was run.")
            return 0
        for task in tasks:
            using, without = (evals.pass_rate(ROOT, task, command, given, args.runs) for given in (True, False))
            print(f"{task.skill}/{task.name}: with the skill {using.share:.0%}, without it {without.share:.0%}")
    except EOFError:
        print("\nNothing was run, because nobody answered. Add --yes to skip the question.")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
