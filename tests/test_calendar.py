from __future__ import annotations

import unittest
from datetime import UTC, date, datetime

from reelskit.cli.app import main
from reelskit.project import schedule, status
from reelskit.work_folder import work_folder


class CalendarTests(unittest.TestCase):
    def test_date_and_status_are_kept_together(self) -> None:
        with work_folder() as folder:
            status.save_publish_on(folder, date(2027, 1, 15))
            self.assertIsNone(status.read_status(folder))
            status.save_status(folder, "approved")
            self.assertEqual(status.read_publish_on(folder), date(2027, 1, 15))
            status.save_publish_on(folder, None)
            self.assertEqual(status.read_status(folder), "approved")

    def test_calendar_lines_are_escaped_folded_and_end_with_crlf(self) -> None:
        planned = [schedule.Planned("a,b;" + "ż" * 60, date(2026, 12, 31), "review")]
        text = schedule.calendar_text(planned, datetime(2026, 12, 1, tzinfo=UTC))
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
        self.assertNotIn("\n", text.replace("\r\n", ""))
        unfolded = text.replace("\r\n ", "")
        self.assertIn("SUMMARY:a\\,b\\;" + "ż" * 60 + " (review)", unfolded)
        self.assertIn("DTEND;VALUE=DATE:20270101", unfolded)

    def test_commands_write_the_calendar(self) -> None:
        with work_folder() as root:
            project = root / "my-film"
            (project / "data").mkdir(parents=True)
            code = main(["status", str(project), "--publish-on", "2027-02-30"])
            self.assertEqual(code, 2)
            code = main(["status", str(project), "--publish-on", "2027-02-03"])
            self.assertEqual(code, 0)
            out = root / "plan.ics"
            code = main(["calendar", "--projects-root", str(root), "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertIn(b"DTSTART;VALUE=DATE:20270203", out.read_bytes())


if __name__ == "__main__":
    unittest.main()
