import unittest
from typing import Any

from support import ROOT, load_script

review_pr = load_script("review_pr")

BODY = "## What changes and why\n\nA new check.\n\n## How it was tested\n\nWith unit tests.\n"


def request(**changes: Any) -> Any:
    data: dict[str, Any] = {
        "title": "Add a margin check for captions",
        "body": BODY,
        "labels": frozenset(),
        "from_bot": False,
        "commits": ("feat: add a margin check",),
        "files": {"src/reelskit/ci.py": 100, "CHANGELOG.md": 100},
    }
    return review_pr.PullRequest(**(data | changes))


def failed(**changes: Any) -> list[str]:
    return [rule for rule, problems in review_pr.review(request(**changes)).items() if problems]


class ReviewTests(unittest.TestCase):
    def test_good_pull_request_passes(self) -> None:
        self.assertEqual(failed(), [])

    def test_titles(self) -> None:
        for title in ("fix: repair the margins", "add a margin check", "Fix", "Add a margin check.", "A" * 101):
            with self.subTest(title=title):
                self.assertEqual(failed(title=title), ["Title"])

    def test_untouched_template_fails(self) -> None:
        template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
        self.assertEqual(len(review_pr.body_problems(template)), len(review_pr.REQUIRED_SECTIONS))

    def test_section_with_only_a_comment_is_empty(self) -> None:
        self.assertEqual(failed(body=BODY.replace("A new check.", "<!-- explain -->")), ["Description"])

    def test_windows_line_endings_are_accepted(self) -> None:
        self.assertEqual(failed(body=BODY.replace("\n", "\r\n")), [])

    def test_commit_types(self) -> None:
        for subject in ("add a check", "feature: add a check", "fix:add a check"):
            with self.subTest(subject=subject):
                self.assertEqual(failed(commits=(subject,)), ["Commits"])

    def test_forbidden_files(self) -> None:
        for name in ("work/a.txt", ".env", "config/.env.local", "cookies.txt", "server.pem", "docs/film.MP4"):
            with self.subTest(name=name):
                self.assertEqual(failed(files={name: 10}), ["Files"])
        self.assertEqual(failed(files={"docs/large.svg": review_pr.MAX_FILE_BYTES + 1}), ["Files"])

    def test_changelog_is_needed_for_code(self) -> None:
        code = {"src/reelskit/ci.py": 10}
        self.assertEqual(failed(files=code), ["Changelog"])
        self.assertEqual(failed(files=code, labels=frozenset({"skip-changelog"})), [])
        self.assertEqual(failed(files={"README.md": 10}), [])

    def test_bots_only_follow_the_file_rule(self) -> None:
        self.assertEqual(failed(from_bot=True, title="bump", body="", commits=("Bump x",)), [])
        self.assertEqual(failed(from_bot=True, files={"a.mp4": 1}), ["Files"])

    def test_report_escapes_table_cells(self) -> None:
        text = review_pr.report({"Title": ["a | b"], "Files": []})
        self.assertIn("| Title | a \\| b |", text)
        self.assertIn("1 of 2 rules", text)


if __name__ == "__main__":
    unittest.main()
