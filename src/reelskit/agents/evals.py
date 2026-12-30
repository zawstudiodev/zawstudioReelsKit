"""Sample tasks of skills in ``evals/<skill>/<task>/`` and the facts that must be true in their results."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from reelskit.agents.skills import SKILLS_DIR
from reelskit.schema import build, read_object
from reelskit.standards import EVAL_CHARS_PER_TOKEN, EVAL_RUNS, EVAL_TIMEOUT_S
from reelskit.work_folder import work_folder

EVALS_DIR = Path("evals")
TASK = "task.json"
FILES = "files"
ANSWER = "answer.md"
AGENT_FOLDERS = (SKILLS_DIR, Path(".claude") / "skills")
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
_LIST_MARK = re.compile(r"^\s*\d+[.)]\s+|^\|\s*\d+\s*(?=\|)", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Fact:
    """One thing to look up with code. ``file`` is a path in the folder of the run, and ``answer.md`` is what the
    agent printed. ``text`` is a regular expression for ``matches`` and ``not_matches``, and a project folder
    stands in ``file`` for ``reels_check``."""

    kind: str
    file: str = ANSWER
    text: str = ""

    def __post_init__(self) -> None:
        if self.kind not in CHECKS:
            raise ValueError(f"kind must be {', '.join(CHECKS)}, not {self.kind!r}")
        if self.kind not in ("exists", "no_new_numbers", "reels_check") and not self.text:
            raise ValueError(f"{self.kind} needs text")


@dataclass(frozen=True, slots=True)
class _TaskFile:
    prompt: str
    facts: tuple[Fact, ...]


@dataclass(frozen=True, slots=True)
class Task:
    skill: str
    name: str
    folder: Path
    prompt: str
    facts: tuple[Fact, ...]

    @property
    def inputs(self) -> list[Path]:
        return sorted(path for path in (self.folder / FILES).rglob("*") if path.is_file())


@dataclass(frozen=True, slots=True)
class Rate:
    passed: int
    runs: int

    @property
    def share(self) -> float:
        return self.passed / self.runs if self.runs else 0.0


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""


def _numbers(text: str) -> set[str]:
    return set(_NUMBER.findall(_LIST_MARK.sub("", text)))


def _new_numbers(fact: Fact, run: Path, task: Task) -> bool:
    known = _numbers("\n".join([task.prompt, *map(_read, task.inputs)]))
    found = run / fact.file
    return found.is_file() and _numbers(_read(found)) <= known


def _reels_check(fact: Fact, run: Path, _: Task) -> bool:
    command = [sys.executable, "-m", "reelskit", "check", fact.file]
    package = str(Path(__file__).resolve().parents[2])
    env = os.environ | {"PYTHONPATH": package}
    return subprocess.run(command, cwd=run, env=env, capture_output=True, check=False).returncode == 0


def _search(text: str, fact: Fact, run: Path) -> bool:
    return re.search(text, _read(run / fact.file), re.IGNORECASE | re.MULTILINE) is not None


CHECKS: dict[str, Callable[[Fact, Path, Task], bool]] = {
    "exists": lambda fact, run, _: (run / fact.file).exists(),
    "contains": lambda fact, run, _: _search(re.escape(fact.text), fact, run),
    "matches": lambda fact, run, _: _search(fact.text, fact, run),
    "not_matches": lambda fact, run, _: (run / fact.file).is_file() and not _search(fact.text, fact, run),
    "no_new_numbers": _new_numbers,
    "reels_check": _reels_check,
}


def load(root: Path, skill: str | None = None) -> list[Task]:
    tasks = []
    for path in sorted((root / EVALS_DIR).glob(f"{skill or '*'}/*/{TASK}")):
        data = build(_TaskFile, read_object(path), path.relative_to(root).as_posix())
        tasks.append(Task(path.parents[1].name, path.parent.name, path.parent, data.prompt, data.facts))
    if not tasks:
        raise ValueError(f"there are no tasks in {(root / EVALS_DIR).as_posix()}" + (f" for {skill}" if skill else ""))
    return tasks


def failed_facts(task: Task, run: Path) -> list[Fact]:
    return [fact for fact in task.facts if not CHECKS[fact.kind](fact, run, task)]


def prepare(root: Path, task: Task, run: Path, with_skill: bool) -> None:
    """Fill the folder of one run with the input files and, when wanted, with the skill."""
    if (task.folder / FILES).is_dir():
        shutil.copytree(task.folder / FILES, run, dirs_exist_ok=True)
    if with_skill:
        for folder in AGENT_FOLDERS:
            shutil.copytree(root / SKILLS_DIR / task.skill, run / folder / task.skill, dirs_exist_ok=True)


def run_once(root: Path, task: Task, command: Sequence[str], with_skill: bool) -> list[Fact]:
    """Run the agent once in an empty folder, give it the prompt on standard input and return the facts that fail."""
    with work_folder("reels-eval-") as run:
        prepare(root, task, run, with_skill)
        done = subprocess.run(
            command,
            cwd=run,
            input=task.prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=EVAL_TIMEOUT_S,
            check=False,
        )
        if done.returncode != 0:
            raise RuntimeError(f"the agent command ended with {done.returncode}: {done.stderr.strip()[-500:]}")
        (run / ANSWER).write_text(done.stdout, encoding="utf-8")
        return failed_facts(task, run)


def pass_rate(root: Path, task: Task, command: Sequence[str], with_skill: bool, runs: int = EVAL_RUNS) -> Rate:
    return Rate(sum(not run_once(root, task, command, with_skill) for _ in range(runs)), runs)


def plan(root: Path, tasks: Sequence[Task], runs: int, cost_per_run: float | None) -> str:
    """Say before the start how many times the model is called, how much it reads at least and what it costs."""
    calls = len(tasks) * runs * 2
    characters = 0
    for task in tasks:
        given = len(task.prompt) + sum(len(_read(path)) for path in task.inputs)
        skill = len(_read(root / SKILLS_DIR / task.skill / "SKILL.md"))
        characters += (given * 2 + skill) * runs
    cost = (
        "not known, give the price of one run with --cost-per-run"
        if cost_per_run is None
        else f"about {calls * cost_per_run:.2f}, from your price of {cost_per_run:g} for one run"
    )
    return "\n".join(
        [
            f"Tasks: {len(tasks)}, runs of each: {runs} with the skill and {runs} without it",
            f"Calls of the agent command: {calls}",
            f"Input of the tasks and skills: at least {characters // EVAL_CHARS_PER_TOKEN} tokens, "
            "without the instructions of the agent and its answers",
            f"Cost: {cost}",
        ]
    )
