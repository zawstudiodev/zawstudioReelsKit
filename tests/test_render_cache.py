import contextlib
import os
import sys
import tempfile
import unittest
import unittest.mock as mock
from collections.abc import Sequence
from pathlib import Path

from reelskit.motion import render, render_cache
from reelskit.motion.camera import MotionError
from reelskit.motion.spec import MotionSpec

PYTHON = getattr(sys, "_base_executable", sys.executable)
FAKE_FFMPEG = "import sys; sys.stdin.buffer.read(); open(sys.argv[-1], 'wb').write(b'segment')"
SPEC = MotionSpec("work/projects/demo/film/index.html", 1.6, samples=1)


class RenderCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.root / "work/projects/demo"
        for folder in ("film", "data", "out"):
            (self.project / folder).mkdir(parents=True)
        (self.project / "data/motion.json").write_text("{}", encoding="utf-8")
        self.page = self.project / "film/index.html"
        self.page.write_text("one", encoding="utf-8")
        self.drawn = 0

    def capture(self, stop_after: int | None = None, scale: float = 1.0) -> list[tuple[int, int]]:
        """Run a render with a fake browser and ffmpeg. Return how many parts were reused and how many there are."""
        reused: list[tuple[int, int]] = []
        test = self

        class Camera:
            def __init__(self, *_: object) -> None:
                pass

            def expose(self, times: Sequence[float]) -> list[bytes]:
                test.drawn += 1
                if stop_after is not None and test.drawn > stop_after:
                    raise RuntimeError("power cut")
                return [b"frame"]

            def animations(self) -> None:
                return

            def close(self) -> None:
                return

        cache = render_cache.open_cache(SPEC, self.root)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        playwright = mock.Mock(sync_playwright=contextlib.nullcontext)
        with (
            mock.patch.dict(sys.modules, {"playwright": mock.Mock(), "playwright.sync_api": playwright}),
            mock.patch("asyncio.get_running_loop"),
            mock.patch.object(render, "serve", return_value=contextlib.nullcontext("http://127.0.0.1")),
            mock.patch.object(render, "Camera", Camera),
            mock.patch.object(render, "joined"),
            mock.patch.object(render, "FFMPEG", [PYTHON, "-c", FAKE_FFMPEG]),
        ):
            report = lambda done, total: reused.append((done, total))  # noqa: E731
            render._capture(
                SPEC, range(48), self.root, folder, 1, scale, folder / "a.mp4", cache=cache, on_reuse=report
            )
        return reused

    def test_stopped_render_continues_from_the_last_finished_part(self) -> None:
        with self.assertRaises(MotionError):
            self.capture(stop_after=30)
        self.assertEqual(self.capture(), [(1, 2)])
        self.assertEqual(self.capture(), [(2, 2)])

    def test_other_size_never_shows_a_part_of_the_first_one(self) -> None:
        self.capture()
        self.assertEqual(self.capture(scale=2.0), [(0, 2)])
        self.assertEqual(self.capture(), [(2, 2)])

    def test_changed_page_never_shows_an_old_part(self) -> None:
        self.capture()
        (self.project / "out/demo.mp4").write_bytes(b"result")
        self.assertEqual(self.capture(), [(2, 2)])
        self.page.write_text("two", encoding="utf-8")
        self.assertEqual(self.capture(), [(0, 2)])
        (self.project / "film/new.css").write_text("", encoding="utf-8")
        self.assertEqual(self.capture(), [(0, 2)])

    def test_oldest_parts_leave_when_the_folder_is_over_its_limit(self) -> None:
        cache = render_cache.RenderCache(self.root / "cache", "state", limit=8)
        for start in (0, 24):
            segment = self.root / "segment.mp4"
            segment.write_bytes(b"12345")
            cache.keep(range(start, start + 24), segment)
        os.utime(cache.path(range(0, 24)), (1, 1))
        cache.trim()
        self.assertEqual(list(cache.folder.iterdir()), [cache.path(range(24, 48))])

    def test_film_that_uses_the_network_has_no_cache(self) -> None:
        spec = MotionSpec(SPEC.page, 1.6, allow_network=("https://example.com",))
        self.assertIsNone(render_cache.open_cache(spec, self.root))
