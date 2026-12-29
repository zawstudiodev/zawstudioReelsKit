from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from reelskit import ci
from reelskit.delivery import hardware
from reelskit.film import remotion
from reelskit.film.hyperframes import INSTALL, PROGRAM
from reelskit.film.stabilize import FILTERS as STABILIZE_FILTERS
from reelskit.motion.camera import CHROMIUM_FIX, NOT_INSTALLED
from reelskit.motion.render import PACKAGES, packages_fix
from reelskit.project import workspace
from reelskit.project.workspace import PROJECTS
from reelskit.sound import speech_filter, speech_model

PYTHON_FIX = {
    "win32": "winget install Python.Python.3.14",
    "darwin": "brew install python@3.14",
    "linux": "sudo apt install python3.14-venv",
}
FFMPEG_FIX = {
    "win32": "winget install Gyan.FFmpeg",
    "darwin": "brew install ffmpeg-full && brew link --overwrite --force ffmpeg-full",
    "linux": "sudo apt install ffmpeg",
}

BINARIES = ("ffmpeg", "ffprobe")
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
    allows: str = ""


@dataclass(frozen=True, slots=True)
class Install:
    """Commands that add one missing part. The next one runs only when the one before it succeeded."""

    part: str
    commands: tuple[tuple[str, ...], ...]


WINGET_FFMPEG = (("winget", "install", "--exact", "--id", "Gyan.FFmpeg"),)
BREW_FFMPEG = (("brew", "install", "ffmpeg-full"), ("brew", "link", "--overwrite", "--force", "ffmpeg-full"))
APT_FFMPEG = (("sudo", "apt-get", "install", "ffmpeg"),)
FFMPEG_INSTALL = {"win32": WINGET_FFMPEG, "darwin": BREW_FFMPEG, "linux": APT_FFMPEG}
OPTIONAL_FILTERS = {
    "zscale": "exact colour conversion of HDR recordings",
    "libvmaf": "VMAF measurements of picture quality",
    "libplacebo": "HDR tone mapping on the graphics card",
    "xpsnr": "`reels render --quality auto`",
}


def check_python(system: str) -> Finding:
    result = ci.check_python()
    message = f"{platform.python_version()} {result.message.partition(' ')[2]}"
    return Finding("python", result.ok, message, PYTHON_FIX[system])


def _listed(kind: str) -> set[str]:
    """Names of the filters or encoders built into ffmpeg."""
    command = ["ffmpeg", "-hide_banner", f"-{kind}"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return set(re.findall(r"^ \S+ +(\w+) ", result.stdout, re.MULTILINE))


def _ffmpeg_version() -> str:
    command = ["ffmpeg", "-version"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    found = re.match(r"ffmpeg version (\S+)", str(result.stdout))
    return f"version {found[1]} " if found else ""


def check_ffmpeg(system: str) -> Finding:
    if absent := [program for program in BINARIES if shutil.which(program) is None]:
        return Finding("ffmpeg", False, f"{' and '.join(absent)} not found in PATH", FFMPEG_FIX[system])
    available = _listed("filters") | _listed("encoders")
    missing = [name for name in (*FILTERS, *ENCODERS) if name not in available]
    message = f"this build has no {', '.join(missing)}" if missing else "found, with every needed filter and encoder"
    message = _ffmpeg_version() + message
    return Finding("ffmpeg", not missing, message, FFMPEG_FIX[system])


def check_stabilizing(system: str) -> Finding:
    """Look for the filters that only a stabilized clip needs. Not every build of ffmpeg has them."""
    available = _listed("filters") if shutil.which("ffmpeg") else set()
    missing = [name for name in STABILIZE_FILTERS if name not in available]
    message = f"ffmpeg has no {' and '.join(missing)}" if missing else "ffmpeg can steady shaky clips"
    return Finding(
        "stabilize", not missing, message, FFMPEG_FIX[system], optional=True, allows="steadying of shaky clips"
    )


def check_optional_filters(system: str) -> list[Finding]:
    available = _listed("filters") if shutil.which("ffmpeg") else set()
    return [
        Finding(
            name,
            name in available,
            f"ffmpeg has the {name} filter" if name in available else f"ffmpeg has no {name}",
            FFMPEG_FIX[system],
            optional=True,
            allows=allows,
        )
        for name, allows in OPTIONAL_FILTERS.items()
    ]


def check_hardware_encoder() -> Finding:
    """Try each encoder of a graphics card, because ffmpeg lists them also without the card."""
    found = hardware.working()
    message = f"{', '.join(found)} can encode drafts" if found else "no graphics card encoder works"
    fix = "a current driver of the graphics card and a full build of ffmpeg, only to make drafts faster"
    return Finding("hardware encoder", bool(found), message, fix, optional=True, allows="faster drafts")


def check_work_folder(root: Path) -> Finding:
    folder = root / workspace.WORK
    try:
        with tempfile.TemporaryFile(dir=folder if folder.is_dir() else root):
            return Finding("work folder", True, "can be written")
    except OSError as error:
        advice = "run reels in a folder where you can create files"
        return Finding("work folder", False, f"cannot write to {folder}: {error.strerror}", advice)


def _versioned(package: str) -> str:
    try:
        return f"{package} {importlib.metadata.version(package)}"
    except importlib.metadata.PackageNotFoundError:
        return package


def check_packages() -> Finding:
    missing = [name for name in PACKAGES if importlib.util.find_spec(name) is None]
    message = f"missing {', '.join(missing)}" if missing else f"installed: {', '.join(map(_versioned, PACKAGES))}"
    return Finding("packages", not missing, message, packages_fix())


def check_chromium(system: str) -> Finding:
    """Start the browser, because a missing system library shows up only then."""
    fix = CHROMIUM_FIX[system]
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
        fix = f"{INSTALL} (needs Node.js 22.19 or newer)"
        return Finding(PROGRAM, False, "not installed", fix, optional=True, allows="films made with HyperFrames")
    result = subprocess.run([program, "--version"], capture_output=True, text=True, check=False)
    ok = result.returncode == 0
    message = f"version {result.stdout.strip()} starts" if ok else "is installed but does not start"
    return Finding(PROGRAM, ok, message, INSTALL, optional=True, allows="films made with HyperFrames")


def uses_remotion(root: Path) -> bool:
    for path in (root / PROJECTS).glob("*/data/film.json"):
        try:
            if json.loads(path.read_text(encoding="utf-8-sig")).get("provider") == remotion.PROVIDER:
                return True
        except (OSError, ValueError, AttributeError) as _:
            continue
    return False


def check_remotion(root: Path) -> list[Finding]:
    """Report on Remotion only when a project uses it."""
    if not uses_remotion(root):
        return []
    projects = list((root / PROJECTS).glob("*/data/film.json"))
    missing: list[str] = []
    if shutil.which("node") is None:
        missing.append("Node.js is not installed")
    if not remotion.enabled():
        missing.append(f"it is off until {remotion.SWITCH}=on, check the license first")
    for path in projects:
        try:
            film = json.loads(path.read_text(encoding="utf-8-sig"))
            if film.get("provider") == remotion.PROVIDER:
                remotion.find_cli(root / str(film.get("composition")), root)
        except (OSError, ValueError, AttributeError) as _:
            continue
        except RuntimeError as error:
            missing.append(str(error))
    message = "; ".join(dict.fromkeys(missing)) or "Node.js and the Remotion CLI of the projects were found"
    fix = f"{remotion.INSTALL}, license: {remotion.LICENSE}"
    return [Finding(remotion.PROVIDER, not missing, message, fix, optional=True, allows="films made with Remotion")]


def check_speech() -> Finding:
    missing = ", ".join(speech_model.missing_packages())
    message = f"missing {missing} for captions from a recording" if missing else "faster-whisper is installed"
    fix = packages_fix(speech_model.EXTRA)
    return Finding("speech", not missing, message, fix, optional=True, allows="captions from a recording")


def check_whisper_filter() -> Finding:
    problem = speech_filter.shortcoming() if shutil.which("ffmpeg") else "cannot be checked without ffmpeg"
    fix = "a build of ffmpeg 9.0 or newer with whisper, only for captions from a recording without faster-whisper"
    message = problem or "found, with word times"
    allows = "captions from a recording without faster-whisper"
    return Finding("whisper filter", not problem, message, fix, optional=True, allows=allows)


def examine(root: Path) -> list[Finding]:
    system = system_name()
    return [
        check_python(system),
        check_ffmpeg(system),
        check_stabilizing(system),
        *check_optional_filters(system),
        check_hardware_encoder(),
        check_work_folder(root),
        check_packages(),
        check_chromium(system),
        check_hyperframes(),
        *check_remotion(root),
        check_speech(),
        check_whisper_filter(),
    ]


def installs(findings: list[Finding], system: str) -> list[Install]:
    """Return what the kit can install itself. Everything else stays advice for the user.

    Linux builds of ffmpeg cannot gain filters, so a present ffmpeg with a missing optional part is left alone there.
    """
    missing = {finding.name for finding in findings if not finding.ok}
    steps = []
    filters = missing & {"stabilize", *OPTIONAL_FILTERS}
    if "ffmpeg" in missing or (filters and system != "linux"):
        steps.append(Install("ffmpeg", FFMPEG_INSTALL[system]))
    if "chromium" in missing and importlib.util.find_spec("playwright") is not None:
        steps.append(Install("chromium", ((sys.executable, "-m", "playwright", "install", "chromium"),)))
    return steps


def system_name() -> str:
    return sys.platform if sys.platform in FFMPEG_FIX else "linux"


def ready_engines(findings: list[Finding]) -> list[str]:
    working = {finding.name for finding in findings if finding.ok}
    return [engine for engine, parts in ENGINES.items() if working.issuperset(parts)]
