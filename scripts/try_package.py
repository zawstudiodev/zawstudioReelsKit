"""Install a built wheel in every way that the docs name, and use it in an empty folder without a clone."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

PROJECT = "work/projects/first-film"
SKILL = Path(".agents") / "skills" / "reel-brief" / "SKILL.md"
PIP = 'python -m pip install "reelskit[motion]"'
UV = 'uv tool install "reelskit[motion]"'
PIPX = 'pipx install --force "reelskit[motion]"'

type Command = list[str]


def run(command: Command, folder: Path, code: int = 0) -> str:
    """Run a command and return all its output. Another exit code or a traceback ends the script."""
    result = subprocess.run(
        command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False
    )
    output = result.stdout.decode("utf-8", errors="replace")
    if result.returncode != code or "Traceback" in output:
        raise SystemExit(f"{' '.join(command)}\nended with {result.returncode} instead of {code}:\n{output}")
    return output


def program(name: str, folder: Path | None = None) -> str:
    found = shutil.which(name, path=folder)
    if found is None:
        raise SystemExit(f"{name} was not found{f' in {folder}' if folder else ''}")
    return found


def with_pip(wheel: Path, home: Path) -> Command:
    run([sys.executable, "-m", "venv", str(home / "venv")], home)
    scripts = home / "venv" / ("Scripts" if sys.platform == "win32" else "bin")
    run([program("python", scripts), "-m", "pip", "install", "--quiet", str(wheel)], home)
    return [program("reels", scripts)]


def with_uv(wheel: Path, home: Path) -> Command:
    run([program("uv"), "tool", "install", "--python", sys.executable, str(wheel)], home)
    return [program("reels", home / "bin")]


def with_uvx(wheel: Path, home: Path) -> Command:
    return [program("uvx"), "--quiet", "--python", sys.executable, "--from", str(wheel), "reelskit"]


def with_pipx(wheel: Path, home: Path) -> Command:
    run([program("pipx"), "install", "--python", sys.executable, str(wheel)], home)
    return [program("reels", home / "bin")]


WAYS: Mapping[str, tuple[Callable[[Path, Path], Command], str]] = {
    "pip": (with_pip, PIP),
    "uv": (with_uv, UV),
    "uvx": (with_uvx, UV),
    "pipx": (with_pipx, PIPX),
}


def expect(text: str, output: str) -> None:
    if text not in output:
        raise SystemExit(f"this text is missing: {text}\n{output}")


def try_commands(reels: Command, folder: Path, advice: str) -> int:
    """Use the kit like somebody who has only the package, and return the number of its commands."""
    expect("reels ", run([*reels, "version"], folder))
    run([*reels, "setup", "films"], folder)
    films = folder / "films"
    for line in (f"check {PROJECT}", f"recommend {PROJECT}", "list", "profiles", "skills list"):
        run([*reels, *line.split()], films)
    run([*reels, "skills", "sync", "--agent", "codex"], films)
    expect("name: reel-brief", (films / SKILL).read_text(encoding="utf-8"))
    expect(advice, run([*reels, "render", PROJECT], films, code=2))
    expect("cloned folder", run([*reels, "ci"], films, code=2))
    names = re.findall(r"\{([a-z,-]+)\}", run([*reels, "--help"], films))[0].split(",")
    for name in names:
        run([*reels, name, "--help"], films)
    return len(names)


def main(arguments: Command) -> int:
    if len(arguments) != 1 or not Path(arguments[0]).is_file():
        print("usage: try_package.py <wheel>", file=sys.stderr)
        return 2
    wheel = Path(arguments[0]).resolve()
    for way, (install, advice) in WAYS.items():
        with tempfile.TemporaryDirectory(prefix="reels-", ignore_cleanup_errors=True) as temporary:
            home, empty = Path(temporary).resolve(), Path(temporary).resolve() / "empty folder"
            empty.mkdir()
            os.environ |= dict.fromkeys(("UV_TOOL_BIN_DIR", "PIPX_BIN_DIR"), str(home / "bin"))
            os.environ |= {"UV_TOOL_DIR": str(home / "tools"), "PIPX_HOME": str(home / "pipx")}
            count = try_commands(install(wheel, home), empty, advice)
        print(f"[OK] {way}: {count} commands work in an empty folder")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
