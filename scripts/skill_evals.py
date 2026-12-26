"""Give the sample tasks of a skill to an agent, with and without the skill, and show how often the facts are true.

Run it by hand, because an agent usually costs money. The cost is shown first, and nothing starts without a yes.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from eval_facts import Fact, Result, Work, check, kind
from reelskit.agents.skills import SKILLS_DIR
from reelskit.agents.sync import TARGETS
from reelskit.cli.console import table

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals"
TASKS = "evals.json"
WITH, WITHOUT = "with_skill", "without_skill"
RUNS, MINUTES = 3, 10
LAST_LINES = 5
PRIVATE = "REELS_"
ENDING = (
    "Work in the current folder. Nobody can answer you now, so write your questions to questions.md. "
    "Do not publish or send anything."
)


@dataclass(frozen=True, slots=True)
class Task:
    """A sample task. ``files`` maps a place in the folder of the agent to a file of the repository."""

    name: str
    prompt: str
    expected: str
    files: dict[str, Path]
    facts: tuple[Fact, ...]


@dataclass(frozen=True, slots=True)
class Plan:
    skill: Path
    place: Path
    tasks: tuple[Task, ...]
    agent: tuple[str, ...]
    groups: tuple[str, ...]
    runs: int
    price: float
    minutes: float
    out: Path

    @property
    def total(self) -> int:
        return len(self.tasks) * self.runs * len(self.groups)


@dataclass(frozen=True, slots=True)
class Run:
    task: str
    group: str
    results: tuple[Result, ...]
    seconds: float

    @property
    def share(self) -> float:
        return sum(result.passed for result in self.results) / len(self.results)


class AgentFailed(RuntimeError):
    """The agent did not work at all, so more runs would only cost money."""


def skills() -> list[str]:
    return sorted(path.parent.name for path in EVALS.glob(f"*/{TASKS}"))


def _task(data: dict[str, Any]) -> Task:
    files = {place: ROOT / source for place, source in data.get("files", {}).items()}
    if missing := [path for path in files.values() if not path.is_file()]:
        raise ValueError(f"task {data['id']}: there is no {missing[0]}")
    for fact in data["facts"]:
        kind(fact)
    return Task(data["id"], data["prompt"], data["expected_output"], files, tuple(data["facts"]))


def load(skill: str) -> tuple[Task, ...]:
    path = EVALS / skill / TASKS
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["skill_name"] != skill:
        raise ValueError(f"{path}: skill_name must be {skill}, the name of the folder")
    return tuple(_task(task) for task in data["evals"])


def cost(plan: Plan) -> str:
    """Say what a start would run and what it can cost. The price of one run comes from the user."""
    groups = " and ".join(f"{plan.runs} x {group.replace('_', ' ')}" for group in plan.groups)
    tasks = ", ".join(task.name for task in plan.tasks)
    return "\n".join(
        [
            f"Skill:   {plan.skill.name}, tasks: {tasks}",
            f"Agent:   {shlex.join(plan.agent)}",
            f"Runs:    {plan.total}, each task {groups}",
            f"Cost:    up to {plan.total * plan.price:.2f} = {plan.total} x {plan.price:.2f}, your price for one run",
            f"Time:    up to {math.ceil(plan.total * plan.minutes)} minutes, {plan.minutes:g} for each run",
            f"Results: {plan.out}",
            "The agent works with your rights on this computer. Set its own limits for files, network and money first.",
        ]
    )


def _write_commands(folder: Path, log: Path) -> None:
    """Put a ``reels`` in the folder that writes every command down before it runs it."""
    folder.mkdir()
    call = [sys.executable, str(ROOT / "scripts" / "eval_reels.py"), str(log)]
    for name, text in (
        ("reels", f'#!/bin/sh\nexec {" ".join(map(shlex.quote, call))} "$@"\n'),
        ("reels.cmd", f"@{subprocess.list2cmdline(call)} %*\r\n"),
    ):
        (folder / name).write_bytes(text.encode())
        (folder / name).chmod(0o755)


def _prepare(folder: Path, plan: Plan, task: Task, group: str) -> None:
    folder.mkdir()
    for place, source in task.files.items():
        (folder / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, folder / place)
    if group == WITH:
        shutil.copytree(plan.skill, folder / plan.place / plan.skill.name)


def _end(process: subprocess.Popen[bytes]) -> None:
    """End the agent with everything that it started, because its command is often only a script around a program."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def _start(plan: Plan, base: Path, output: IO[bytes]) -> subprocess.Popen[bytes]:
    """Start the agent without the access tokens and webhook addresses of the kit."""
    path = os.pathsep.join([str(base / "bin"), os.environ.get("PATH", "")])
    own = {name: value for name, value in os.environ.items() if not name.upper().startswith(PRIVATE)}
    return subprocess.Popen(
        [shutil.which(plan.agent[0]) or plan.agent[0], *plan.agent[1:]],
        cwd=base / "folder",
        env={**own, "PATH": path},
        stdin=subprocess.PIPE,
        stdout=output,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )


def _call(plan: Plan, task: Task, base: Path) -> bool:
    """Run the agent with the task as its input. Return False when it ran out of time."""
    with (base / "agent.txt").open("wb") as output:
        process = _start(plan, base, output)
        try:
            process.communicate(f"{task.prompt}\n\n{ENDING}\n".encode(), timeout=plan.minutes * 60)
        except subprocess.TimeoutExpired:
            return False
        finally:
            if process.poll() is None:
                _end(process)
    if process.returncode:
        lines = (base / "agent.txt").read_text(encoding="utf-8", errors="replace").splitlines()
        raise AgentFailed(f"the agent ended with code {process.returncode}\n" + "\n".join(lines[-LAST_LINES:]))
    return True


def _grade(plan: Plan, task: Task, base: Path, in_time: bool) -> tuple[Result, ...]:
    if not in_time:
        return tuple(Result(fact["text"], False, f"no answer in {plan.minutes:g} minutes") for fact in task.facts)
    log = base / "commands.txt"
    commands = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    work = Work(base / "folder", tuple(commands), task.prompt, task.files)
    return tuple(check(fact, work) for fact in task.facts)


def _save(plan: Plan, run: Run, number: int, base: Path) -> None:
    """Keep the files of a run for a person, with the names of the Agent Skills guide for the results."""
    target = plan.out / f"eval-{run.task}" / run.group / f"run-{number}"
    shutil.copytree(base / "folder", target / "outputs", ignore=shutil.ignore_patterns(plan.place.parts[0]))
    for name in ("agent.txt", "commands.txt"):
        if (base / name).is_file():
            shutil.copyfile(base / name, target / name)
    passed = sum(result.passed for result in run.results)
    summary = {"passed": passed, "failed": len(run.results) - passed, "total": len(run.results), "pass_rate": run.share}
    _write(target / "grading.json", {"assertion_results": [r._asdict() for r in run.results], "summary": summary})
    _write(target / "timing.json", {"duration_ms": round(run.seconds * 1000)})


def _write(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _run(plan: Plan, task: Task, group: str, number: int) -> Run:
    """Work in a temporary folder outside of the repository, where the agent finds no other skill of the kit."""
    with tempfile.TemporaryDirectory(prefix="skill-eval-", ignore_cleanup_errors=True) as name:
        base = Path(name).resolve()
        _write_commands(base / "bin", base / "commands.txt")
        _prepare(base / "folder", plan, task, group)
        start = time.monotonic()
        in_time = _call(plan, task, base)
        seconds = time.monotonic() - start
        run = Run(task.name, group, _grade(plan, task, base, in_time), seconds)
        _save(plan, run, number, base)
    return run


def execute(plan: Plan) -> Iterator[Run]:
    """Take turns between the groups, so that an early stop leaves results for both."""
    for number in range(1, plan.runs + 1):
        for task in plan.tasks:
            for group in plan.groups:
                run = _run(plan, task, group, number)
                facts = sum(result.passed for result in run.results)
                print(f"{task.name}, {group.replace('_', ' ')}, run {number}: {facts} of {len(run.results)} facts")
                yield run


def _figures(values: Sequence[float]) -> dict[str, float]:
    return {"mean": round(statistics.fmean(values), 3), "stddev": round(statistics.pstdev(values), 3)}


def benchmark(runs: Sequence[Run]) -> dict[str, Any]:
    """Sum up the runs in the fields of ``benchmark.json`` from the Agent Skills guide."""
    summary: dict[str, Any] = {}
    for group in dict.fromkeys(run.group for run in runs):
        own = [run for run in runs if run.group == group]
        summary[group] = {
            "pass_rate": _figures([run.share for run in own]),
            "time_seconds": _figures([run.seconds for run in own]),
        }
    if len(summary) == 2:
        summary["delta"] = {
            name: round(summary[WITH][name]["mean"] - summary[WITHOUT][name]["mean"], 3) for name in summary[WITH]
        }
    return {"run_summary": summary}


def _cell(runs: Sequence[Run]) -> str:
    if not runs:
        return "-"
    whole = sum(run.share == 1 for run in runs)
    return f"{whole} of {len(runs)} runs, {statistics.fmean(run.share for run in runs):.0%} of facts"


def _missed(runs: Sequence[Run]) -> list[str]:
    """Name the facts that were not true with the skill, the most frequent one first, with the last evidence."""
    own = [(run.task, result) for run in runs if run.group == WITH for result in run.results if not result.passed]
    evidence = {(task, result.text): result.evidence for task, result in own}
    counted = Counter((task, result.text) for task, result in own).most_common()
    return [f"  {number} x {task}: {text} ({evidence[task, text]})" for (task, text), number in counted]


def report(runs: Sequence[Run]) -> str:
    groups = list(dict.fromkeys(run.group for run in runs))
    names = [*dict.fromkeys(run.task for run in runs), "all"]
    rows = [
        [name, *(_cell([run for run in runs if run.group == group and name in (run.task, "all")]) for group in groups)]
        for name in names
    ]
    text = table(["task", *(group.replace("_", " ") for group in groups)], rows)
    missed = _missed(runs)
    return "\n".join([text, *(["Not true with the skill:", *missed] if missed else [])])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        usage="%(prog)s SKILL [options] [-- AGENT ...]",
        description=__doc__,
        epilog="AGENT is a command that reads the task from its standard input and ends when it is done.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("skill", choices=skills())
    parser.add_argument("--price", type=float, help="what one run costs at most, in your currency")
    parser.add_argument("--runs", type=int, default=RUNS, help=f"runs of each task (default: {RUNS})")
    parser.add_argument("--task", action="append", help="only this task, can be repeated")
    parser.add_argument("--no-baseline", action="store_true", help="leave out the runs without the skill")
    parser.add_argument("--minutes", type=float, default=MINUTES, help=f"time limit of a run (default: {MINUTES})")
    parser.add_argument("--agent", choices=sorted(TARGETS), help="where the agent looks for skills, as in skills sync")
    parser.add_argument("--skills", type=Path, default=ROOT / SKILLS_DIR, help="folder with another version of skills")
    parser.add_argument("--out", type=Path, default=ROOT / "work" / "evals", help="folder for the results")
    return parser


def _plan(args: argparse.Namespace, agent: Sequence[str]) -> Plan:
    tasks = load(args.skill)
    if unknown := set(args.task or []) - {task.name for task in tasks}:
        raise ValueError(f"no task {', '.join(sorted(unknown))}. There are: {', '.join(task.name for task in tasks)}")
    if not (args.skills / args.skill / "SKILL.md").is_file():
        raise ValueError(f"there is no {args.skill}/SKILL.md in {args.skills}")
    if agent and (args.price is None or args.price < 0):
        raise ValueError("add --price with the cost of one run, so that the whole cost is known before the start")
    if args.runs < 1 or args.minutes <= 0:
        raise ValueError("--runs and --minutes must be more than 0")
    return Plan(
        skill=args.skills / args.skill,
        place=TARGETS.get(args.agent) or SKILLS_DIR,
        tasks=tuple(task for task in tasks if task.name in (args.task or [task.name])),
        agent=tuple(agent),
        groups=(WITH,) if args.no_baseline else (WITH, WITHOUT),
        runs=args.runs,
        price=args.price or 0,
        minutes=args.minutes,
        out=args.out.resolve() / args.skill / datetime.now().strftime("%Y-%m-%d-%H%M%S"),
    )


def _finish(plan: Plan, runs: Sequence[Run]) -> None:
    if runs:
        _write(plan.out / "benchmark.json", benchmark(runs))
        print(f"\n{report(runs)}\n\nLook at the files too, facts do not measure taste: {plan.out}")


def main(arguments: list[str]) -> int:
    split = arguments.index("--") if "--" in arguments else len(arguments)
    args = _parser().parse_args(arguments[:split])
    try:
        plan = _plan(args, arguments[split + 1 :])
    except ValueError as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 2
    if not plan.agent:
        print("\n".join(f"{task.name}: {task.expected}" for task in plan.tasks))
        print(f"{plan.total} runs. To start them, add --price and, after --, the command of your agent.")
        return 0
    print(cost(plan))
    if not _agreed():
        print("Nothing was started.")
        return 0
    runs: list[Run] = []
    try:
        for run in execute(plan):
            runs.append(run)
    except (AgentFailed, OSError, KeyboardInterrupt) as error:
        print(f"[FAIL] stopped: {error or 'by you'}", file=sys.stderr)
        return 1
    finally:
        _finish(plan, runs)
    return 0


def _agreed() -> bool:
    try:
        return input("Start? [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        print()
        return False


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
