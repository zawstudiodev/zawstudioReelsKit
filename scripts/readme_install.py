"""Print the install commands from the README, so that CI runs exactly what a user copies."""

from __future__ import annotations

import re
import sys
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
HEADINGS = {"windows": "### Windows", "macos": "### macOS", "linux": "### Linux"}
SAMPLE = "### Check that it works"
PARTS = ("programs", "project")
WINGET_CONSENT = " --accept-source-agreements --accept-package-agreements --disable-interactivity"


def code_block(text: str, heading: str) -> str:
    """Return the first code block under a heading and never one from the next section."""
    section = text.partition(f"\n{heading}\n")[2]
    intro, fence, rest = section.partition("\n```")
    if not fence or re.search(r"^#", intro, re.MULTILINE):
        raise ValueError(f"no code block under '{heading}' in the README")
    return rest.partition("\n")[2].partition("```")[0]


def unattended(command: str) -> str:
    """Answer the questions that a person would confirm in the terminal."""
    if command.startswith("winget install "):
        return command + WINGET_CONSENT
    return command.replace("apt install ", "apt install -y ")


def commands(text: str, system: str, part: str) -> list[str]:
    programs, _, project = code_block(text, HEADINGS[system]).partition("\n\n")
    block = programs if part == "programs" else f"{project}\n{code_block(text, SAMPLE)}"
    lines = [unattended(line) for line in block.splitlines() if line.strip()]
    return [f"call {line} || exit /b 1" for line in lines] if system == "windows" else lines


def main(arguments: list[str]) -> int:
    if len(arguments) != 2 or arguments[0] not in HEADINGS or arguments[1] not in PARTS:
        print(f"usage: readme_install.py {{{','.join(HEADINGS)}}} {{{','.join(PARTS)}}}", file=sys.stderr)
        return 2
    print("\n".join(commands(README.read_text(encoding="utf-8"), *arguments)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
