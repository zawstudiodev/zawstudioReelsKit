from __future__ import annotations

import shutil
from pathlib import Path
from typing import NamedTuple

from reelskit.agents.skills import SKILLS_DIR


class Target(NamedTuple):
    """An agent tool: the folder that needs copies, or ``None`` when it reads ``.agents/skills``, and its signs."""

    title: str
    folder: Path | None
    docs: str
    checked: str
    commands: tuple[str, ...]
    settings: Path

    @property
    def reads(self) -> Path:
        return self.folder or SKILLS_DIR


TARGETS = {
    "claude-code": Target(
        "Claude Code",
        Path(".claude") / "skills",
        "https://code.claude.com/docs/en/skills",
        "2026-12-26",
        ("claude",),
        Path(".claude"),
    ),
    "cline": Target(
        "Cline",
        Path(".cline") / "skills",
        "https://docs.cline.bot/customization/skills",
        "2026-12-26",
        ("cline",),
        Path(".cline"),
    ),
    "codex": Target(
        "Codex",
        None,
        "https://developers.openai.com/codex/skills",
        "2026-12-26",
        ("codex",),
        Path(".codex"),
    ),
    "cursor": Target(
        "Cursor",
        None,
        "https://cursor.com/docs/skills",
        "2026-12-26",
        ("cursor", "cursor-agent"),
        Path(".cursor"),
    ),
    "gemini-cli": Target(
        "Gemini CLI",
        None,
        "https://geminicli.com/docs/cli/skills/",
        "2026-12-26",
        ("gemini",),
        Path(".gemini"),
    ),
    "github-copilot": Target(
        "GitHub Copilot",
        None,
        "https://docs.github.com/en/copilot/concepts/agents/about-agent-skills",
        "2026-12-26",
        ("copilot",),
        Path(".copilot"),
    ),
    "opencode": Target(
        "OpenCode",
        None,
        "https://opencode.ai/docs/skills/",
        "2026-12-26",
        ("opencode",),
        Path(".config") / "opencode",
    ),
    "qwen-code": Target(
        "Qwen Code",
        None,
        "https://qwenlm.github.io/qwen-code-docs/en/users/features/skills/",
        "2026-12-26",
        ("qwen",),
        Path(".qwen"),
    ),
    "windsurf": Target(
        "Windsurf (Devin Desktop)",
        None,
        "https://docs.devin.ai/desktop/cascade/skills",
        "2026-12-26",
        ("windsurf", "devin"),
        Path(".config") / "devin",
    ),
}


def _sign(target: Target, home: Path) -> str | None:
    command = next((name for name in target.commands if shutil.which(name)), None)
    if command:
        return f"command {command}"
    return f"folder ~/{target.settings.as_posix()}" if (home / target.settings).is_dir() else None


def installed(home: Path) -> dict[str, str]:
    """Return the tools of this computer with the sign of each: its command, or its settings folder at home."""
    signs = {name: _sign(target, home) for name, target in TARGETS.items()}
    return {name: sign for name, sign in signs.items() if sign}
