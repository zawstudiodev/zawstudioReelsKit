from __future__ import annotations

import shutil
from pathlib import Path

from reelskit.agents.skills import discover

TARGETS: dict[str, Path | None] = {
    "codex": None,
    "claude-code": Path(".claude") / "skills",
}


def sync(agent: str, root: Path) -> list[Path]:
    """Copy skills for agents that cannot read ``.agents/skills`` and return the new folders."""
    if agent not in TARGETS:
        raise ValueError(f"unknown agent '{agent}'. Available: {', '.join(sorted(TARGETS))}")
    target = TARGETS[agent]
    if target is None:
        return []
    skills, problems = discover(root)
    if problems:
        raise ValueError(f"skills have problems: {'; '.join(problems)}")
    return [shutil.copytree(skill.path.parent, root / target / skill.name, dirs_exist_ok=True) for skill in skills]
