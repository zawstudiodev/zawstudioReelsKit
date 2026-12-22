"""Check a pull request against the rules in CONTRIBUTING.md."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
COMMIT = re.compile(r"(feat|fix|docs|chore): \S")
TITLE_PREFIX = re.compile(r"(\w+)(\([\w-]+\))?!?: ")
TITLE_LENGTH = range(10, 101)
MAX_FILE_BYTES = 1_000_000
MEDIA_SUFFIXES = frozenset({".avi", ".m4a", ".m4v", ".mkv", ".mov", ".mp3", ".mp4", ".wav", ".webm"})
SECRET_SUFFIXES = frozenset({".cookies", ".key", ".p12", ".pem", ".pfx"})
SECRET_NAMES = frozenset({"cookies.txt", "id_ed25519", "id_rsa"})
REQUIRED_SECTIONS = ("What changes and why", "How it was tested")
SKIP_CHANGELOG = "skip-changelog"


@dataclass(frozen=True, slots=True)
class PullRequest:
    title: str
    body: str
    labels: frozenset[str]
    from_bot: bool
    commits: tuple[str, ...]
    files: dict[str, int]


def title_problems(title: str) -> list[str]:
    problems: list[str] = []
    if TITLE_PREFIX.match(title):
        problems.append(
            "The title starts with a type prefix. Keep prefixes in commits and write a plain sentence here."
        )
    elif not title[:1].isupper():
        problems.append("The title must start with a capital letter.")
    if len(title) not in TITLE_LENGTH:
        problems.append(f"The title must have from {TITLE_LENGTH[0]} to {TITLE_LENGTH[-1]} characters.")
    if title.endswith("."):
        problems.append("The title must not end with a full stop.")
    return problems


def body_problems(body: str) -> list[str]:
    """Report template sections that are missing or hold nothing but comments."""
    text = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL).replace("\r\n", "\n")
    parts = re.split(r"^## +(.+?) *$", text, flags=re.MULTILINE)
    sections = dict(zip(parts[1::2], parts[2::2], strict=True))
    return [
        f"The section '{name}' in the description is empty."
        for name in REQUIRED_SECTIONS
        if not sections.get(name, "").strip()
    ]


def commit_problems(commits: tuple[str, ...]) -> list[str]:
    return [
        f"The commit '{subject}' needs a type: feat, fix, docs or chore."
        for subject in commits
        if not COMMIT.match(subject)
    ]


def _is_secret(path: Path) -> bool:
    name = path.name.lower()
    is_environment = name.startswith(".env") and name != ".env.example"
    return is_environment or name in SECRET_NAMES or path.suffix.lower() in SECRET_SUFFIXES


def file_problems(files: dict[str, int]) -> list[str]:
    problems: list[str] = []
    for name, size in files.items():
        path = Path(name)
        if path.parts[0] == "work":
            problems.append(f"{name} is in the private work folder.")
        elif _is_secret(path):
            problems.append(f"{name} looks like a file with secrets.")
        elif path.suffix.lower() in MEDIA_SUFFIXES:
            problems.append(f"{name} is a recording. Media stays out of the repository.")
        elif size > MAX_FILE_BYTES:
            problems.append(f"{name} is larger than {MAX_FILE_BYTES // 1_000_000} MB.")
    return problems


def changelog_problems(files: dict[str, int], labels: frozenset[str]) -> list[str]:
    changes_code = any(name.startswith("src/") for name in files)
    if not changes_code or "CHANGELOG.md" in files or SKIP_CHANGELOG in labels:
        return []
    return [f"The code changes, but CHANGELOG.md does not. Add an entry or the '{SKIP_CHANGELOG}' label."]


def review(request: PullRequest) -> dict[str, list[str]]:
    """Return the problems of every rule. Bots only have to follow the rule about files."""
    results = {"Files": file_problems(request.files)}
    if request.from_bot:
        return results
    return {
        "Title": title_problems(request.title),
        "Description": body_problems(request.body),
        "Commits": commit_problems(request.commits),
        **results,
        "Changelog": changelog_problems(request.files, request.labels),
    }


def report(results: dict[str, list[str]]) -> str:
    failed = sum(map(bool, results.values()))
    verdict = f"{failed} of {len(results)} rules need a change." if failed else "All rules are met."
    lines = ["## Contribution rules", "", verdict, "", "| Rule | Result |", "|---|---|"]
    for name, problems in results.items():
        details = "<br>".join(problem.replace("|", "\\|") for problem in problems)
        lines.append(f"| {name} | {details or 'OK'} |")
    return "\n".join([*lines, "", "The rules are in `CONTRIBUTING.md`.", ""])


def _git(*arguments: str) -> str:
    command = ["git", *arguments]
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def load(event: dict[str, Any]) -> PullRequest:
    data = event["pull_request"]
    base, head = data["base"]["sha"], data["head"]["sha"]
    names = _git("diff", "-z", "--name-only", "--diff-filter=d", f"{base}...{head}").split("\0")[:-1]
    return PullRequest(
        title=data["title"],
        body=data["body"] or "",
        labels=frozenset(label["name"] for label in data["labels"]),
        from_bot=data["user"]["type"] == "Bot",
        commits=tuple(_git("log", "--no-merges", "--format=%s", f"{base}..{head}").splitlines()),
        files={name: int(_git("cat-file", "-s", f"{head}:{name}")) for name in names},
    )


def _annotation(rule: str, problem: str) -> str:
    message = problem.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::error title={rule}::{message}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="Markdown file for the review comment")
    arguments = parser.parse_args()
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    results = review(load(event))
    text = report(results)
    arguments.report.write_text(text, encoding="utf-8")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(text)
    for rule, problems in results.items():
        for problem in problems:
            print(_annotation(rule, problem))
    return 1 if any(results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
