"""Prepares a folder to work in for a user who installed the package and has no clone."""

from __future__ import annotations

from pathlib import Path

from reelskit.agents.skills import SETUP_MARK, SKILLS_DIR, repository_root
from reelskit.project import workspace

PACKED_SKILLS = Path("agents") / "packed_skills"


def skills_source() -> Path:
    """Return the skills of the kit. The build packs them next to the code, a clone keeps them in ``.agents``."""
    package = Path(__file__).resolve().parents[1]
    packed = package / PACKED_SKILLS
    return packed if packed.is_dir() else package.parents[1] / SKILLS_DIR


def prepare(folder: Path) -> list[Path]:
    """Create ``work`` and copy the missing skill files. No file that is already there changes."""
    workspace.prepare(folder)
    if repository_root(folder.resolve()) == folder.resolve():
        return []
    source = skills_source()
    files = {
        folder / SKILLS_DIR / file.relative_to(source): file.read_bytes()
        for file in sorted(source.rglob("*"))
        if file.is_file() and "__pycache__" not in file.parts
    }
    files[folder / SETUP_MARK] = b"Made by `reels setup`.\n"
    files[folder / ".gitignore"] = f"{workspace.WORK.as_posix()}/\n".encode()
    written: list[Path] = []
    for target, content in files.items():
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            written.append(target)
    return written
