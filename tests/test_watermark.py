import json
import tempfile
import unittest
from pathlib import Path

from reelskit.delivery.profiles import SIZES, VERTICAL
from reelskit.delivery.timing import Span
from reelskit.film import ffmpeg
from reelskit.film.spec import FilmSpec
from reelskit.project import theme, watermark
from reelskit.schema import SpecError
from reelskit.standards import WATERMARK_SIZE

MARK = {"file": "work/assets/brand/mark.png"}


def project(mark: object) -> Path:
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    root = Path(folder.name)
    path = root / "work" / "assets" / "brand" / "theme.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"watermark": mark}), encoding="utf-8")
    return root


class WatermarkTests(unittest.TestCase):
    def test_a_theme_can_hold_only_a_watermark_with_the_defaults(self) -> None:
        mark = theme.load(project(MARK)).watermark
        assert mark is not None
        self.assertEqual((mark.corner, mark.size, mark.opacity), ("bottom-right", WATERMARK_SIZE, 1.0))

    def test_wrong_values_are_problems_of_the_theme(self) -> None:
        wrong = ({"corner": "middle"}, {"size": 0.9}, {"opacity": 0}, {"file": "../mark.png"}, {"colour": "x"})
        for change in wrong:
            with self.subTest(change=change), self.assertRaises(SpecError) as caught:
                theme.load(project(MARK | change))
            self.assertIn("theme.json: watermark", str(caught.exception))

    def test_a_missing_file_is_named_and_the_file_counts_as_used(self) -> None:
        root = project(MARK)
        self.assertEqual(
            theme.missing_watermark(root), ["theme.json: missing file work/assets/brand/mark.png of watermark"]
        )
        self.assertEqual(theme.load(root).page_files(""), ["work/assets/brand/theme.json", MARK["file"]])

    def test_the_mark_stays_inside_the_free_edges_at_any_size(self) -> None:
        mark = watermark.Watermark(MARK["file"], "top-left")
        full = watermark.place(mark, VERTICAL, (1080, 1920))
        half = watermark.place(mark, VERTICAL, (540, 960))
        self.assertEqual(full.width, round(WATERMARK_SIZE * 1080))
        self.assertEqual((full.horizontal[0], full.vertical[0]), ("left", "top"))
        self.assertAlmostEqual(half.vertical[1], full.vertical[1] / 2, delta=1)

    def test_the_page_script_runs_only_in_the_film_page(self) -> None:
        script = watermark.page_script(watermark.Watermark("work/my mark.png", opacity=0.5), VERTICAL)
        self.assertIn("window === window.top", script)
        self.assertIn("/work/my%20mark.png", script)
        self.assertIn("opacity: 0.5;", script)

    def test_a_text_film_lays_the_mark_over_the_scenes(self) -> None:
        spec = FilmSpec.from_dict(
            {
                "duration_s": 2,
                "size": [1080, 1920],
                "background": "#000000",
                "font": "f.ttf",
                "scenes": [{"start": 0, "end": 2, "text": "Hi", "size": 90, "y": 900}],
            }
        )
        mark = watermark.Watermark(MARK["file"], opacity=0.5)
        command = ffmpeg.build_still_command(spec, Span(0, 1, 30), Path("a.png"), SIZES["1080p"], mark=mark)
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn(ffmpeg.WATERMARK_FILE, command)
        self.assertIn("[0:v]scale=130:-1,format=rgba,colorchannelmixer=aa=0.5[mark]", graph)
        self.assertIn("[mark]overlay=x=W-w-", graph)
        self.assertNotIn("[mark]", ffmpeg.build_filter_graph(spec))


if __name__ == "__main__":
    unittest.main()
