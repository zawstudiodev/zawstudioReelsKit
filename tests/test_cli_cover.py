import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.delivery.contrast import Contrast
from reelskit.delivery.profiles import SIZES
from reelskit.delivery.text_frame import ShownText, TextFrame
from reelskit.film.providers import FfmpegProvider, HyperframesProvider
from reelskit.film.spec import FilmSpec
from reelskit.project.cover_check import Cover
from reelskit.standards import LAYOUT_SIZE
from support import touch
from test_versions import VersionTestCase

TITLE = ShownText("Order today", 200, 100, 880, 200, 100)
CONTRAST = Contrast(4.567, (255, 255, 255), (113, 113, 113))


class CoverTestCase(VersionTestCase):
    """Compares and saves covers. The engine gives frames without a file, so nothing is drawn or measured."""

    def setUp(self) -> None:
        super().setUp()
        self.frames = self.enterContext(mock.patch("reelskit.film.text_frames.text_frames", side_effect=self.draw))
        self.enterContext(mock.patch("reelskit.project.cover_check.examine", side_effect=self.examine))
        self.sheet = self.enterContext(
            mock.patch("reelskit.project.cover_sheet.save_sheet", side_effect=lambda _, out: touch(out))
        )
        self.export = self.enterContext(
            mock.patch("reelskit.delivery.stills.export", side_effect=lambda _, out, **__: touch(out))
        )
        self.still = self.enterContext(
            mock.patch.object(FfmpegProvider, "still", side_effect=lambda *arguments: touch(arguments[3]))
        )
        self.texts: tuple[ShownText, ...] = ()

    def draw(self, _: FilmSpec, __: Path, frames: Sequence[int], ___: Path) -> list[TextFrame]:
        return [TextFrame(Path(f"{frame}.png"), Path(), Path(), *LAYOUT_SIZE, self.texts) for frame in frames]

    def examine(self, at_s: float | None, frame: TextFrame) -> Cover:
        return Cover(at_s, frame, (CONTRAST,) * len(frame.texts), 5.06)

    def cover(self, *options: str, code: int = 0) -> str:
        return self.run_reels("cover", str(self.project), *options, code=code)

    def values(self, *options: str) -> dict[str, Any]:
        result: dict[str, Any] = json.loads(self.cover(*options, "--json"))["data"]
        return result

    def with_own_cover(self) -> None:
        film = json.loads((self.project / "data" / "film.json").read_text(encoding="utf-8"))
        self.write("data/film.json", film | {"cover": {"text": "B"}})


class ChoiceTests(CoverTestCase):
    def test_film_without_a_cover_needs_a_moment(self) -> None:
        message = "[FAIL] choose a moment with --at, film.json has no cover of its own\n"
        self.assertEqual(self.cover(code=2), message)

    def test_own_cover_is_the_default_and_joins_every_comparison(self) -> None:
        self.with_own_cover()
        for options, moments in (
            ((), [None]),
            (("--at", "1"), [1]),
            (("--at", "1", "2"), [1, 2, None]),
            (("--at", "2", "1", "2"), [2, 1, None]),
        ):
            with self.subTest(options=options):
                self.assertEqual([cover["at_s"] for cover in self.values(*options)["covers"]], moments)

    def test_comparison_has_a_limit_and_no_options_of_one_cover(self) -> None:
        for options, message in (
            (("--at", *"1234567"), "7 covers do not fit on one picture, choose 6 or fewer"),
            (("--at", "1", "2", "--grid"), "--grid and --size belong to one cover, so give only one moment with them"),
            (("--at", "1", "2", "--size", "4k"), "--grid and --size belong to one cover, so give only one"),
            (("--at", "1", "15"), "15 s is outside the film"),
        ):
            with self.subTest(message):
                self.assertIn(message, self.cover(*options, code=2))
        self.sheet.assert_not_called()


class OneCoverTests(CoverTestCase):
    def test_cover_is_measured_in_the_layout_and_saved_in_the_output_size(self) -> None:
        output = self.cover("--at", "2", "--size", "4k", "--grid")
        self.assertEqual(self.still.call_args.args[4], SIZES["4k"])
        self.assertEqual(self.frames.call_args.args[2], [60])
        pictures = [Path(call.args[0]).name for call in self.export.call_args_list]
        self.assertEqual(pictures, ["cover.png", "cover.png"])
        self.assertIn(f"saved the cover, 4k (2160 x 3840): {self.out / 'cover.png'}\n", output)
        self.assertIn(f"{self.out / 'cover.grid.png'}\n", output)

    def test_problems_are_warnings_without_a_number(self) -> None:
        self.texts = (TITLE,)
        output = self.cover("--at", "2")
        self.assertIn('[WARN] a 3:4 profile grid cuts the text "Order today" by 140 px at the top', output)

    def test_own_cover_is_drawn_as_a_film_of_its_own(self) -> None:
        self.with_own_cover()
        self.cover()
        self.assertEqual([scene.text for scene in self.still.call_args.args[0].scenes], ["B"])


class ComparisonTests(CoverTestCase):
    def test_sheet_table_and_advice_name_every_cover(self) -> None:
        self.with_own_cover()
        self.texts = (TITLE,)
        output = self.cover("--at", "1.5", "3")
        rows = [line.split() for line in output.splitlines() if line[:1].isdigit()]
        self.assertEqual([row[:2] for row in rows], [["1", "1.5"], ["2", "3"], ["3", "own"]])
        for number in (1, 2, 3):
            self.assertIn(f'[WARN] cover {number}: a 3:4 profile grid cuts the text "Order today"', output)
        self.assertIn(f"[OK] saved 3 covers side by side: {self.out / 'covers.png'}\n", output)
        self.assertIn(f"reels cover {self.project} --at 1.5, or without --at for the own cover\n", output)

    def test_values_describe_every_text(self) -> None:
        self.texts = (TITLE, ShownText("small", 200, 900, 300, 940, 40))
        first, second = self.values("--at", "1", "2")["covers"]
        self.assertEqual((first["number"], second["number"], first["edge_width_px"]), (1, 2, 5.1))
        self.assertEqual(
            first["texts"],
            [
                {"text": "Order today", "size_px": 100, "readable_in_grid": True, "contrast": 4.57},
                {"text": "small", "size_px": 40, "readable_in_grid": False, "contrast": 4.57},
            ],
        )

    def test_animated_film_draws_its_cover_page_apart(self) -> None:
        (self.project / "data" / "film.json").unlink()
        pages = [touch(self.project / "film" / name).as_posix() for name in ("index.html", "cover.html")]
        self.write("data/motion.json", {"page": pages[0], "duration": 4, "cover": pages[1]})
        drawn: list[tuple[str, list[float]]] = []

        def photograph(spec: Any, _: Path, times: Sequence[float], *__: Any) -> list[TextFrame]:
            drawn.append((spec.page, list(times)))
            return [TextFrame(Path("a.png"), Path(), Path(), *LAYOUT_SIZE) for _ in times]

        with mock.patch("reelskit.motion.text_frames.text_frames", side_effect=photograph):
            covers = self.values("--at", "1", "2")["covers"]
            self.values()
        self.assertEqual([cover["at_s"] for cover in covers], [1, 2, None])
        self.assertEqual(drawn, [(pages[0], [1, 2]), (pages[1], [0]), (pages[1], [0])])


class CompositionTests(CoverTestCase):
    def test_composition_gives_a_cover_without_texts(self) -> None:
        page = touch(self.project / "index.html").as_posix()
        self.write("data/film.json", {"duration_s": 4, "composition": page})
        with (
            mock.patch.object(HyperframesProvider, "available", return_value=True),
            mock.patch.object(HyperframesProvider, "still", return_value=Path("cover.png")),
        ):
            self.assertEqual(self.values("--at", "1")["covers"][0]["texts"], [])
        self.frames.assert_not_called()
        self.assertEqual(self.export.call_args.args[0], Path("cover.png"))
