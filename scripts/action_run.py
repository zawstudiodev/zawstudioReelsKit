"""Run the steps of the GitHub Action on one film project and write its summary. It publishes nothing."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

COMMANDS = ("check", "sheet", "draft", "all")
QUALITIES = ("draft", "standard")
SCENE_LISTS = {"data/film.json": "scenes", "data/timeline.json": "parts"}

Reels = Sequence[str]


def reels(command: Reels, *arguments: str) -> tuple[int, dict[str, Any]]:
    done = subprocess.run(
        [*command, *arguments, "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    try:
        report = json.loads(done.stdout)
    except ValueError:
        text = (done.stderr.strip() or done.stdout.strip() or "reels printed nothing")[-2000:]
        report = {"messages": [{"level": "fail", "text": text}], "data": {}}
    return done.returncode, report


def annotation(kind: str, text: str) -> str:
    escaped = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::{kind} title=reels::{escaped}"


def _texts(report: dict[str, Any], level: str) -> list[str]:
    return [str(message["text"]) for message in report.get("messages", []) if message.get("level") == level]


def _scenes(content: str, key: str) -> list[Any]:
    try:
        found = json.loads(content).get(key, [])
    except (AttributeError, ValueError):
        return []
    return found if isinstance(found, list) else []


def changed_scenes(project: Path, base: str) -> str:
    """Compare the scene list of the project with the one of the commit ``base``."""
    if not base:
        return "not compared, because there is no base commit"
    known = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], capture_output=True, check=False)
    if known.returncode:
        return "not known, the base commit is missing (check out with `fetch-depth: 0`)"
    for name, key in SCENE_LISTS.items():
        path = project / name
        if not path.is_file():
            continue
        old = subprocess.run(
            ["git", "show", f"{base}:./{path.as_posix()}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if old.returncode:
            return "all, the scene list is new"
        before, after = _scenes(old.stdout, key), _scenes(path.read_text(encoding="utf-8"), key)
        changed = [
            str(number + 1)
            for number in range(max(len(before), len(after)))
            if before[number : number + 1] != after[number : number + 1]
        ]
        return ", ".join(changed) or "none in the scene list"
    return "not known, this film has no scene list"


def run(project: Path, command: str, quality: str, out: Path, base: str, program: Reels) -> int:
    out.mkdir(parents=True, exist_ok=True)
    code, report = reels(program, "check", str(project))
    failed = code != 0
    for text in _texts(report, "fail"):
        print(annotation("error", text))
    for text in _texts(report, "warn"):
        print(annotation("warning", text))
    data = report.get("data", {})
    length = data.get("reel", {}).get("duration_s")
    lines = [
        f"### Film `{project.as_posix()}`",
        "",
        f"- Checks: {'failed' if failed else 'passed'}, {data.get('warnings', 0)} warnings",
        *[f"  - {text}" for text in _texts(report, "fail")],
        f"- Length: {f'{length} s' if length is not None else 'not known'}",
    ]
    loudness = "not measured, no film was made"
    if not failed and command in ("sheet", "all"):
        code, report = reels(program, "frames", str(project), "--zones", "--out", str(out / "sheet.png"))
        failed |= code != 0
        for text in _texts(report, "fail"):
            print(annotation("error", text))
    if not failed and command in ("draft", "all"):
        film = out / "draft.mp4"
        code, report = reels(program, "render", str(project), "--quality", quality, "--out", str(film))
        failed |= code != 0
        for text in _texts(report, "fail"):
            print(annotation("error", text))
        if film.is_file():
            _, measured = reels(program, "loudness", str(film))
            value = measured.get("data", {}).get("loudness_lufs")
            loudness = f"{value} LUFS" if value is not None else "no sound track"
    lines += [f"- Loudness: {loudness}", f"- Changed scenes: {changed_scenes(project, base)}", ""]
    summary = "\n".join(lines)
    print(summary)
    if target := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(target, "a", encoding="utf-8") as file:
            file.write(summary + "\n")
    return int(failed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--command", choices=COMMANDS, default="all")
    parser.add_argument("--quality", choices=QUALITIES, default="draft")
    parser.add_argument("--out", type=Path, required=True, help="folder for the sheet and the film")
    parser.add_argument("--base", default="", help="commit to compare the scenes with")
    args = parser.parse_args()
    if args.project.is_absolute() or ".." in args.project.parts or not args.project.is_dir():
        print(annotation("error", f"no project folder in the repository: {args.project.as_posix()}"))
        return 1
    return run(args.project, args.command, args.quality, args.out, args.base, ["reels"])


if __name__ == "__main__":
    sys.exit(main())
