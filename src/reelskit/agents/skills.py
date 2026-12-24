from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SKILLS_DIR = Path(".agents") / "skills"
_BLOCK = re.compile(r"[>|][+-]?")


@dataclass(frozen=True, slots=True)
class Skill:
    name: str
    description: str
    path: Path


def _unquote(value: str) -> str:
    """Read a quoted YAML text. Any other value stays as it is."""
    if len(value) < 2 or value[0] != value[-1] or value[0] not in "'\"":
        return value
    inner = value[1:-1]
    return inner.replace("''", "'") if value[0] == "'" else re.sub(r'\\(["\\])', r"\1", inner)


def parse_frontmatter(text: str) -> dict[str, str]:
    """Parse the flat YAML subset used in SKILL.md headers: plain and quoted texts and ``>`` or ``|`` blocks."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("the file must start with a --- header")
    if "---" not in lines[1:]:
        raise ValueError("the header is not closed with ---")
    fields: dict[str, str] = {}
    blocks: set[str] = set()
    current: str | None = None
    for line in lines[1 : lines.index("---", 1)]:
        if line.startswith(" ") and current:
            fields[current] = f"{fields[current]} {line.strip()}".strip()
        elif ":" in line:
            key, _, value = line.partition(":")
            current = key.strip()
            fields[current] = value.strip()
            if _BLOCK.fullmatch(fields[current]):
                blocks.add(current)
                fields[current] = ""
    return {key: value if key in blocks else _unquote(value) for key, value in fields.items()}


def discover(root: Path) -> tuple[list[Skill], list[str]]:
    """Return all skills together with any header problems."""
    base = root / SKILLS_DIR
    if not base.is_dir():
        return [], [f"missing folder {SKILLS_DIR.as_posix()}"]
    skills: list[Skill] = []
    problems: list[str] = []
    for path in sorted(base.glob("*/SKILL.md")):
        folder = path.parent.name
        try:
            fields = parse_frontmatter(path.read_text(encoding="utf-8-sig"))
        except ValueError as error:
            problems.append(f"{folder}: {error}")
            continue
        if fields.get("name") != folder:
            problems.append(f"{folder}: name must match the folder")
        if not fields.get("description"):
            problems.append(f"{folder}: missing description")
        skills.append(Skill(folder, fields.get("description", ""), path))
    return skills, problems
