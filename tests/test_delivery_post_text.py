import json
import tempfile
import unittest
from pathlib import Path

from reelskit.delivery.post_text import hashtags, length, post_notes
from reelskit.delivery.profiles import PLATFORMS, PostLimits
from reelskit.project.config import default_config, warnings


def limits(name: str) -> PostLimits:
    post = PLATFORMS[name].post
    assert post is not None
    return post


class CountTests(unittest.TestCase):
    def test_each_platform_counts_in_its_own_way(self) -> None:
        for platform, text, expected in (
            ("instagram", "Za\u017c\u00f3\u0142\u0107 \U0001f389", 8),
            ("tiktok", "a\U0001f389", 3),
            ("threads", "a\U0001f389", 5),
            ("x", "a \u6f22 https://example.com/a/very/long/address", 28),
            ("x", "\U0001f468\u200d\U0001f469\u200d\U0001f467\U0001f44d\U0001f3fd\U0001f1f5\U0001f1f1", 6),
        ):
            with self.subTest(platform, text=text):
                self.assertEqual(length(text, limits(platform)), expected)

    def test_numbers_and_parts_of_links_are_no_hashtags(self) -> None:
        self.assertEqual(hashtags("#sale #2026 (#\u0142\u00f3d\u017a) no#tag &#x27; https://a.pl/#part"), 2)

    def test_limits_have_the_published_values(self) -> None:
        found = {name: (item.post.characters, item.post.hashtags) for name, item in PLATFORMS.items() if item.post}
        self.assertEqual(
            found,
            {
                "instagram": (2200, 30),
                "tiktok": (2200, None),
                "youtube": (5000, 60),
                "linkedin": (3000, None),
                "x": (280, None),
                "threads": (500, 1),
                "pinterest": (800, None),
                "snapchat": (160, None),
            },
        )


class NoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, text: str, name: str = "publish.md") -> None:
        (self.project / name).write_text(text, encoding="utf-8")

    def test_only_a_text_above_the_limit_is_named(self) -> None:
        self.assertEqual(post_notes(self.project, ("snapchat",)), [])
        self.write("a" * 160 + "\n")
        self.assertEqual(post_notes(self.project, ("snapchat", "facebook")), [])
        self.write("a" * 161)
        self.assertEqual(
            post_notes(self.project, ("snapchat",)),
            ["publish.md has 161 characters, the limit for snapchat is 160"],
        )

    def test_the_file_of_a_platform_wins(self) -> None:
        self.write("#a " * 31)
        self.write("short", "publish.tiktok.md")
        self.assertEqual(
            post_notes(self.project, ("instagram", "tiktok")),
            ["publish.md has 31 hashtags, the limit for instagram is 30"],
        )

    def test_a_file_in_another_encoding_is_named(self) -> None:
        (self.project / "publish.md").write_bytes("\u0142".encode("utf-16"))
        self.assertIn("cannot read publish.md: save it as UTF-8", post_notes(self.project, ("x",))[0])

    def test_check_looks_at_every_platform_behind_all(self) -> None:
        (self.project / "data").mkdir()
        (self.project / "data" / "reel.json").write_text(json.dumps(default_config("reel")), encoding="utf-8")
        self.write("a" * 2201)
        found = [note for note in warnings(self.project) if note.startswith("publish.md")]
        self.assertEqual(
            found,
            [f"publish.md has 2201 characters, the limit for {name} is 2200" for name in ("instagram", "tiktok")],
        )


if __name__ == "__main__":
    unittest.main()
