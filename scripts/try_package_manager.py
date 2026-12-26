"""Install, use, update and remove the kit with Homebrew, Scoop or winget. The packages come from this computer."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple

PORT = 8765
FORMULA = "zawstudiodev/tap/reelskit"
SCOOP_MANIFEST = "current/reelskit.json"
WINGET_NAME = "ZAWStudio Reels Kit"
WINGET_YES = ("--accept-source-agreements", "--disable-interactivity")
WINGET_SETTINGS = "Packages/Microsoft.DesktopAppInstaller_8wekyb3d8bbwe/LocalState/settings.json"
PROJECT = "work/projects/first-film"
FILM = f"{PROJECT}/out/first-film.mp4"

type Step = Callable[[Path], None]


class Manager(NamedTuple):
    """The steps get the folder with the files of one version. ``leftovers`` names what a removal has to delete."""

    install: Step
    update: Step
    remove: Step
    leftovers: Callable[[], list[Path]]


def run(*command: str, folder: Path | None = None) -> str:
    """Run a command, show its output and return it. A failed command ends the script."""
    print("$", *command, flush=True)
    program = shutil.which(command[0], path=search_path())
    if program is None:
        raise SystemExit(f"{command[0]} was not found")
    environment = os.environ | {"PATH": search_path()}
    result = subprocess.run(
        [program, *command[1:]],
        cwd=folder,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        check=False,
    )
    output = result.stdout.decode("utf-8", errors="replace")
    print(output, flush=True)
    if result.returncode != 0:
        raise SystemExit(f"{command[0]} ended with {result.returncode}")
    return output


def search_path() -> str:
    """Return PATH as a new terminal gets it. An installation on Windows does not change the open one."""
    if sys.platform != "win32":
        return os.environ["PATH"]
    code = "('User', 'Machine' | ForEach-Object { [Environment]::GetEnvironmentVariable('Path', $_) }) -join ';'"
    command = ["powershell", "-NoProfile", "-Command", code]
    fresh = subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()
    return f"{fresh};{os.environ['PATH']}"


def tap() -> Path:
    return Path(run("brew", "--repository", "zawstudiodev/tap").strip())


def copy_formula(files: Path) -> None:
    shutil.copy2(files / "reelskit.rb", tap() / "Formula")


def brew_install(files: Path) -> None:
    os.environ |= dict.fromkeys(("HOMEBREW_NO_AUTO_UPDATE", "HOMEBREW_NO_INSTALL_CLEANUP"), "1")
    run("brew", "tap-new", "--no-git", "zawstudiodev/tap")
    copy_formula(files)
    run("brew", "install", FORMULA)
    run("brew", "style", FORMULA)
    run("brew", "audit", "--strict", "--formula", FORMULA)
    run("brew", "test", FORMULA)


def brew_update(files: Path) -> None:
    copy_formula(files)
    run("brew", "upgrade", FORMULA)


def brew_remove(_files: Path) -> None:
    run("brew", "uninstall", FORMULA)


def brew_leftovers() -> list[Path]:
    return list(Path(run("brew", "--cellar").strip()).glob("reelskit"))


def offer(files: Path) -> None:
    """Put the manifest where the address stays the same for every version, like the latest release on GitHub."""
    place = files.parent / SCOOP_MANIFEST
    place.parent.mkdir(exist_ok=True)
    shutil.copy2(files / place.name, place)


def scoop_install(files: Path) -> None:
    offer(files)
    run("scoop", "install", f"http://127.0.0.1:{PORT}/{SCOOP_MANIFEST}")


def scoop_update(files: Path) -> None:
    offer(files)
    run("scoop", "update", "reelskit")


def scoop_remove(_files: Path) -> None:
    run("scoop", "uninstall", "reelskit")


def scoop_leftovers() -> list[Path]:
    return list((Path.home() / "scoop" / "apps").glob("reelskit"))


def winget(command: str, files: Path) -> None:
    """Give winget a folder that holds nothing but the manifest, as it asks for."""
    with tempfile.TemporaryDirectory() as folder:
        for manifest in files.glob("ZAWStudio.ReelsKit*.yaml"):
            shutil.copy2(manifest, folder)
        run("winget", "validate", "--manifest", folder)
        run("winget", command, "--manifest", folder, "--accept-package-agreements", *WINGET_YES)


def winget_install(files: Path) -> None:
    run("winget", "settings", "--enable", "LocalManifestFiles")
    settings = Path(os.environ["LOCALAPPDATA"]) / WINGET_SETTINGS
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"network": {"downloader": "wininet"}}), encoding="utf-8")
    winget("install", files)


def winget_update(files: Path) -> None:
    winget("upgrade", files)


def winget_remove(_files: Path) -> None:
    run("winget", "uninstall", "--name", WINGET_NAME, "--exact", *WINGET_YES)


def winget_leftovers() -> list[Path]:
    return list((Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Packages").glob("ZAWStudio.ReelsKit*"))


MANAGERS = {
    "homebrew": Manager(brew_install, brew_update, brew_remove, brew_leftovers),
    "scoop": Manager(scoop_install, scoop_update, scoop_remove, scoop_leftovers),
    "winget": Manager(winget_install, winget_update, winget_remove, winget_leftovers),
}


@contextmanager
def served(folder: Path) -> Iterator[str]:
    """Serve the packages on this computer only and return the address."""
    handler = partial(SimpleHTTPRequestHandler, directory=str(folder))
    with ThreadingHTTPServer(("127.0.0.1", PORT), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()


def contents(folder: Path) -> dict[str, str]:
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def expect(condition: bool, problem: str) -> None:
    if not condition:
        raise SystemExit(problem)


@contextmanager
def untouched(work: Path) -> Iterator[None]:
    before = contents(work)
    yield
    expect(contents(work) == before, "the work folder changed")


def expect_version(files: Path) -> None:
    found = run("reels", "version").strip()
    expect(found == f"reels {files.name}", f"reels {files.name} was expected, not {found}")


def try_manager(manager: Manager, old: Path, new: Path, films: Path) -> None:
    """Make a film with the first version, then prove that an update and a removal do not touch the work folder."""
    manager.install(old)
    expect_version(old)
    run("reels", "setup", str(films), "--yes")
    run("reels", "doctor", folder=films)
    run("reels", "render", PROJECT, "--quality", "draft", folder=films)
    expect((films / FILM).is_file(), f"{FILM} is missing")
    with untouched(films / "work"):
        manager.update(new)
    expect_version(new)
    run("reels", "check", PROJECT, folder=films)
    with untouched(films / "work"):
        manager.remove(new)
    expect(shutil.which("reels", path=search_path()) is None, "reels is still there after the removal")
    expect(not manager.leftovers(), f"the removal left {manager.leftovers()}")


def main(arguments: list[str]) -> int:
    if len(arguments) != 3 or arguments[0] not in MANAGERS or not all(Path(path).is_dir() for path in arguments[1:]):
        print(f"usage: try_package_manager.py {'|'.join(MANAGERS)} <old version> <new version>", file=sys.stderr)
        return 2
    old, new = (Path(path).resolve() for path in arguments[1:])
    with served(old.parent), tempfile.TemporaryDirectory(prefix="reels ") as temporary:
        try_manager(MANAGERS[arguments[0]], old, new, Path(temporary).resolve() / "films")
    print(f"[OK] {arguments[0]}: installed, used, updated and removed, the work folder is the same")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
