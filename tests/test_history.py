import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.integrations.events import KNOWN_EVENTS, EventLog
from reelskit.project import workspace

SOURCE = Path(__file__).resolve().parents[1] / "src" / "reelskit"


class HistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_reels(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(arguments))
        return code, out.getvalue()

    def names(self) -> list[str]:
        return [record["event"] for record in EventLog(self.root / workspace.EVENTS).read()]

    def test_life_of_a_film_from_the_brief_to_approval(self) -> None:
        project = "work/projects/sea"
        self.assertEqual(self.run_reels("init", "sea")[0], 0)
        self.run_reels("check", project)
        self.assertEqual(self.run_reels("approve", project, "--note", "ok")[0], 0)
        self.assertEqual(self.names()[0], "project_created")
        self.assertEqual(self.names()[-1], "project_approved")
        code, out = self.run_reels("events", "--project", "sea")
        self.assertEqual(code, 0)
        self.assertIn('"note": "ok"', out)
        self.assertNotIn(str(self.root), (self.root / workspace.EVENTS).read_text(encoding="utf-8"))

    def test_rejection_and_refused_notes(self) -> None:
        self.run_reels("init", "sea")
        self.assertEqual(self.run_reels("approve", "work/projects/sea", "--reject")[0], 0)
        self.assertEqual(self.names()[-1], "project_rejected")
        self.assertEqual(self.run_reels("approve", "work/projects/sea", "--note", "x" * 201)[0], 2)
        self.assertEqual(self.run_reels("approve", "work/projects/none")[0], 2)
        self.assertEqual(len(self.names()), 2)

    def test_approve_and_status_tell_the_same(self) -> None:
        project = "work/projects/sea"
        self.run_reels("init", "sea")
        for flags, expected in (((), "approved"), (("--reject",), "draft")):
            with self.subTest(expected):
                self.run_reels("approve", project, *flags)
                self.assertIn(f"the status of sea is {expected}", self.run_reels("status", "sea")[1])
        self.run_reels("status", "sea", "approved")
        self.assertEqual(self.names()[-1], "project_approved")

    def test_old_log_is_still_read(self) -> None:
        log = self.root / workspace.EVENTS
        log.parent.mkdir(parents=True)
        log.write_text('{"event": "publish_requested", "project": "sea"}\n', encoding="utf-8")
        self.assertIn("publish_requested", self.run_reels("events")[1])

    def test_every_known_event_is_written_somewhere(self) -> None:
        events = SOURCE / "integrations" / "events.py"
        code = "".join(path.read_text(encoding="utf-8") for path in SOURCE.rglob("*.py") if path != events)
        built = {"check_passed", "check_failed", "project_approved", "project_rejected"}
        self.assertEqual([name for name in KNOWN_EVENTS - built if f'"{name}"' not in code], [])


if __name__ == "__main__":
    unittest.main()
