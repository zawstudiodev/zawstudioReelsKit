"""A free stand-in for an agent: it knows the example answers, but uses only commands that its skill names."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1] / "evals"


def answer(prompt: str) -> Path:
    for path in EVALS.glob("*/evals.json"):
        for task in json.loads(path.read_text(encoding="utf-8"))["evals"]:
            if prompt.startswith(task["prompt"]):
                return path.parent / "answers" / str(task["id"])
    raise SystemExit("this task has no example answer")


def work(source: Path, folder: Path, reels: Callable[[list[str]], object], skill: str | None = None) -> None:
    """Make new projects first, because their files come next. Without ``skill`` every command is allowed."""
    listed = source / "commands.txt"
    lines = listed.read_text(encoding="utf-8").splitlines() if listed.is_file() else []
    commands = [line.split() for line in lines if skill is None or f"reels {line.split()[0]}" in skill]
    for command in commands:
        if command[0] == "init":
            reels(command)
    shutil.copytree(source, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("commands.txt"))
    for command in commands:
        if command[0] != "init":
            reels(command)


def run_from_path(command: list[str]) -> None:
    subprocess.run([shutil.which("reels") or "reels", *command])


if __name__ == "__main__":
    here = Path.cwd()
    texts = [path.read_text(encoding="utf-8") for path in here.glob(".*/skills/*/SKILL.md")]
    work(answer(sys.stdin.buffer.read().decode()), here, run_from_path, "\n".join(texts))
