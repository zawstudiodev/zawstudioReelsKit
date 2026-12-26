from __future__ import annotations

import importlib.metadata
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from reelskit import __version__, ci, optional_filters
from reelskit.film.hyperframes import INSTALL, PROGRAM
from reelskit.motion.camera import NOT_INSTALLED, chromium_fix
from reelskit.motion.render import PACKAGES, packages_fix
from reelskit.project import workspace

PYTHON_FIX = {
    "win32": "winget install Python.Python.3.14",
    "darwin": "brew install python@3.14",
    "linux": "sudo apt install python3.14-venv",
}
FFMPEG_FIX = {
    "win32": "winget install Gyan.FFmpeg",
    "darwin": "brew install ffmpeg-full && brew link --overwrite --force ffmpeg-full",
    "linux": "sudo apt update && sudo apt install ffmpeg",
}
FULL_FFMPEG = FFMPEG_FIX | {"linux": FFMPEG_FIX["darwin"]}

FILTERS = ("drawtext", "loudnorm", "tmix")
ENCODERS = ("libx264", "aac")
SHARED = ("python", "ffmpeg", "work folder")
ENGINES = {
    "ffmpeg": SHARED,
    "motion": (*SHARED, "packages", "chromium"),
    "hyperframes": (*SHARED, "hyperframes"),
}


@dataclass(frozen=True, slots=True)
class Finding:
    """One checked part. ``fix`` is a command or a piece of advice for a part that does not work.

    An ``optional`` part is only for people who already use that engine.
    """

    name: str
    ok: bool
    message: str
    fix: str = ""
    optional: bool = False


def check_kit() -> Finding:
    return Finding("reelskit", True, f"version {__version__}")


def check_python(system: str) -> Finding:
    result = ci.check_python()
    return Finding("python", result.ok, result.message, PYTHON_FIX[system])


def _ask_ffmpeg(question: str) -> str:
    command = ["ffmpeg", "-hide_banner", question]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return result.stdout


def _listed(kind: str) -> set[str]:
    """Names of the filters or encoders built into ffmpeg."""
    return set(re.findall(r"^ \S+ +(\w+) ", _ask_ffmpeg(f"-{kind}"), re.MULTILINE))


def _ffmpeg_version() -> str:
    """Return the version as the build writes it, for example ``7.1.5-0+deb13u1``."""
    found = re.match(r"ffmpeg version (\S+)", _ask_ffmpeg("-version"))
    return f"version {found[1]}" if found else "unknown version"


def check_ffmpeg(system: str) -> Finding:
    if absent := [program for program in ("ffmpeg", "ffprobe") if shutil.which(program) is None]:
        return Finding("ffmpeg", False, f"{' and '.join(absent)} not found in PATH", FFMPEG_FIX[system])
    available = _listed("filters") | _listed("encoders")
    missing = [name for name in (*FILTERS, *ENCODERS) if name not in available]
    state = f"has no {', '.join(missing)}" if missing else "has every needed filter and encoder"
    return Finding("ffmpeg", not missing, f"{_ffmpeg_version()} {state}", FFMPEG_FIX[system])


def check_work_folder(root: Path) -> Finding:
    folder = root / workspace.WORK
    try:
        with tempfile.TemporaryFile(dir=folder if folder.is_dir() else root):
            return Finding("work folder", True, "can be written")
    except OSError as error:
        advice = "run reels in a folder where you can create files"
        return Finding("work folder", False, f"cannot write to {folder}: {error.strerror}", advice)


def _package_version(name: str) -> str:
    try:
        return f"{name} {importlib.metadata.version(name)}"
    except importlib.metadata.PackageNotFoundError:
        return name


def check_packages() -> Finding:
    if missing := [name for name in PACKAGES if importlib.util.find_spec(name) is None]:
        return Finding("packages", False, f"missing {', '.join(missing)}", packages_fix())
    return Finding("packages", True, ", ".join(map(_package_version, PACKAGES)))


def check_chromium(system: str) -> Finding:
    """Start the browser, because a missing system library shows up only then."""
    fix = chromium_fix(system)
    if importlib.util.find_spec("playwright") is None:
        return Finding("chromium", False, "cannot be checked without the playwright package", fix)
    from playwright.sync_api import Error, sync_playwright

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            version = browser.version
            browser.close()
    except Error as error:
        missing = NOT_INSTALLED in str(error)
        return Finding("chromium", False, "is not installed" if missing else "is installed but does not start", fix)
    return Finding("chromium", True, f"version {version} starts")


def check_hyperframes() -> Finding:
    program = shutil.which(PROGRAM)
    if program is None:
        return Finding(PROGRAM, False, "not installed", f"{INSTALL} (needs Node.js 22.19 or newer)", optional=True)
    result = subprocess.run([program, "--version"], capture_output=True, text=True, check=False)
    ok = result.returncode == 0
    message = f"version {result.stdout.strip()} starts" if ok else "is installed but does not start"
    return Finding(PROGRAM, ok, message, INSTALL, optional=True)


def check_filters() -> list[optional_filters.OptionalFilter]:
    return optional_filters.examine(_listed("filters") if shutil.which("ffmpeg") else set())


def current_system() -> str:
    return sys.platform if sys.platform in FFMPEG_FIX else "linux"


def examine(root: Path) -> list[Finding]:
    system = current_system()
    return [
        check_kit(),
        check_python(system),
        check_ffmpeg(system),
        check_work_folder(root),
        check_packages(),
        check_chromium(system),
        check_hyperframes(),
    ]


def ready_engines(findings: list[Finding]) -> list[str]:
    working = {finding.name for finding in findings if finding.ok}
    return [engine for engine, parts in ENGINES.items() if working.issuperset(parts)]
