import contextlib
import io
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from support import load_script, touch

try_package_manager = load_script("try_package_manager")


class FakeComputer:
    """A computer whose package manager does what the test asks for, and a kit that saves one film."""

    def __init__(self, films: Path) -> None:
        self.films = films
        self.version = ""
        self.touches_work = False

    def install(self, files: Path) -> None:
        self.version = files.name

    def remove(self, _files: Path) -> None:
        self.version = ""
        if self.touches_work:
            (self.films / try_package_manager.FILM).unlink()

    def run(self, *command: str, folder: Path | None = None) -> str:
        if command[1] == "render":
            touch(self.films / try_package_manager.FILM, b"film")
        if command[1] == "check":
            touch(self.films / "work" / "events.jsonl", self.version.encode())
        return f"reels {self.version}\n"

    def which(self, _name: str, path: str) -> str | None:
        return "reels" if self.version else None


class TryPackageManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.computer = FakeComputer(self.root / "films")
        self.left: list[Path] = []
        self.enterContext(mock.patch.object(try_package_manager, "run", self.computer.run))
        self.enterContext(mock.patch.object(try_package_manager, "search_path", return_value=""))
        self.enterContext(mock.patch("shutil.which", self.computer.which))

    def attempt(self, update: bool = True) -> None:
        change = self.computer.install if update else lambda _files: None
        steps = (self.computer.install, change, self.computer.remove, lambda: self.left)
        manager = try_package_manager.Manager(*steps)
        try_package_manager.try_manager(manager, self.root / "1.0", self.root / "2.0", self.computer.films)

    def test_whole_life_of_an_installation(self) -> None:
        self.attempt()
        self.assertEqual((self.computer.films / try_package_manager.FILM).read_bytes(), b"film")

    def test_failures_are_found(self) -> None:
        with self.assertRaisesRegex(SystemExit, "reels 2.0 was expected, not reels 1.0"):
            self.attempt(update=False)
        self.left = [self.root / "Cellar"]
        with self.assertRaisesRegex(SystemExit, "the removal left"):
            self.attempt()
        self.left, self.computer.touches_work = [], True
        with self.assertRaisesRegex(SystemExit, "the work folder changed"):
            self.attempt()

    def test_files_are_served_from_this_computer(self) -> None:
        touch(self.root / "1.0" / "reelskit.json", b"{}")
        with (
            mock.patch.object(try_package_manager, "PORT", 0),
            contextlib.redirect_stderr(io.StringIO()),
            try_package_manager.served(self.root) as address,
            urllib.request.urlopen(f"{address}/1.0/reelskit.json", timeout=10) as response,
        ):
            self.assertEqual(response.read(), b"{}")


if __name__ == "__main__":
    unittest.main()
