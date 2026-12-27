import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelskit.cli.app import main
from reelskit.shell import open_file, quoted


class OpenFileTests(unittest.TestCase):
    def test_windows_opens_the_file_with_its_default_program(self) -> None:
        with mock.patch("sys.platform", "win32"), mock.patch("os.startfile", create=True) as start:
            open_file(Path("film.mp4"))
        start.assert_called_once_with(Path("film.mp4").resolve())

    def test_other_systems_start_their_opener_without_waiting(self) -> None:
        for system, opener in (("darwin", "open"), ("linux", "xdg-open")):
            with self.subTest(system), mock.patch("sys.platform", system), mock.patch("subprocess.Popen") as start:
                open_file(Path("film.mp4"))
            self.assertEqual(start.call_args.args[0], [opener, str(Path("film.mp4").resolve())])


class QuotedTests(unittest.TestCase):
    def test_only_a_path_that_a_shell_would_split_gets_quotes(self) -> None:
        for path in ("work/projects/my-film", "C:\\films\\żółw_2", "../film.mp4", "~/reels"):
            with self.subTest(path):
                self.assertEqual(quoted(path), path)
        for path in ("work/my film", "a&b", "film (2)", "it's"):
            with self.subTest(path):
                self.assertEqual(quoted(path), f'"{path}"')

    def test_commands_in_messages_can_be_copied(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        Path("my film", "data").mkdir(parents=True)
        for command, advice in (
            (["loop", "my film"], '`reels render "my film"`'),
            (["review", "my film"], '`reels render "my film"`'),
            (["notes", "my film"], '`reels notes "my film" FILE`'),
            (["captions", "my film"], 'reels captions "my film" <file>'),
        ):
            with self.subTest(command), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(main(command), 2)
                self.assertIn(advice, errors.getvalue())


if __name__ == "__main__":
    unittest.main()
