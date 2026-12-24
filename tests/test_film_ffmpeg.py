import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest import mock

from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.delivery.timing import Span
from reelskit.film import ffmpeg
from reelskit.film.ffmpeg import LINE_SPACING, build_command, build_filter_graph, build_still_command
from reelskit.film.providers import get_provider
from reelskit.film.soundtrack import Track
from support import film_spec, scene, touch

LOGO = {"x": 340, "y": 560, "w": 400}


class FilterGraphTests(unittest.TestCase):
    def test_expressions_escape_commas_and_audio_is_normalized(self) -> None:
        graph = build_filter_graph(film_spec())
        self.assertIn("clip((t-0)/0.4\\,0\\,1)", graph)
        self.assertIn("between(t\\,4\\,10)", graph)
        self.assertIn("loudnorm=I=-14", graph)
        self.assertIn("[vout]", graph)

    def test_own_track_replaces_the_tone(self) -> None:
        track = Track(Path("song.mp3"), "volume=0.5")
        for spec, number in ((film_spec(), 0), (film_spec(logo="brand/logo.png"), 1)):
            with self.subTest(input=number):
                graph = build_filter_graph(spec, track)
                self.assertIn(f"[{number}:a:0]volume=0.5[aout]", graph)
                self.assertNotIn("sine", graph)
                command = build_command(spec, Path("out.mp4"), track=track)
                self.assertEqual(command.count("-i"), number + 1)
                self.assertLess(command.index("song.mp3"), command.index("-filter_complex"))

    def test_every_text_line_becomes_its_own_filter(self) -> None:
        graph = build_filter_graph(film_spec(scenes=[scene(text="A\nB", size=80, y=800)]))
        self.assertIn("textfile=scene0_line0.txt", graph)
        self.assertIn("textfile=scene0_line1.txt", graph)
        self.assertIn(f"y={800 + round(80 * LINE_SPACING)}", graph)

    def test_text_is_drawn_without_expansion(self) -> None:
        graph = build_filter_graph(film_spec(scenes=[scene(text="Sale 50% off")]))
        self.assertIn("textfile=scene0_line0.txt:expansion=none:", graph)
        self.assertNotIn("50%", graph)

    def test_scene_font_is_used(self) -> None:
        graph = build_filter_graph(film_spec(scenes=[scene(font="fonts/Bold.ttf")]))
        self.assertIn("fontfile=font1.ttf", graph)

    def test_box_is_drawn_only_during_its_scene(self) -> None:
        box = {"x": 130, "y": 620, "w": 140, "h": 8, "color": "#2563EB"}
        graph = build_filter_graph(film_spec(scenes=[scene(start=1, end=3, boxes=[box])]))
        self.assertIn("drawbox=x=130:y=620:w=140:h=8:color=0x2563EB:t=fill:enable=between(t\\,1\\,3)", graph)

    def test_logo_is_scaled_and_overlaid(self) -> None:
        graph = build_filter_graph(film_spec(logo="brand/logo.png", scenes=[scene(end=4, logo=LOGO)]))
        self.assertIn("[0:v]split=1[src0]", graph)
        self.assertIn("[src0]scale=400:-1,format=rgba[lg0]", graph)
        self.assertIn("overlay=x=340:y=560:enable=between(t\\,0\\,4)", graph)

    def test_scene_logo_without_a_file_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "no logo file"):
            build_filter_graph(film_spec(scenes=[scene(logo=LOGO)]))


class CommandTests(unittest.TestCase):
    def test_encoding_settings_are_social_ready(self) -> None:
        command = " ".join(build_command(film_spec(), Path("out.mp4")))
        self.assertIn("-crf 16", command)
        self.assertIn("-pix_fmt yuv420p", command)

    def test_layout_grows_with_the_output_size(self) -> None:
        box = {"x": 130, "y": 620, "w": 140, "h": 8, "color": "#2563EB"}
        spec = film_spec(scenes=[scene(size=90, y=800, boxes=[box])])
        command = " ".join(build_command(spec, Path("out.mp4"), SIZES["4k"], QUALITIES["master"]))
        for part in ("s=2160x3840", "drawbox=x=260:y=1240:w=280:h=16", "fontsize=180", "-crf 12", "-maxrate 68M"):
            self.assertIn(part, command)

    def test_span_is_cut_after_the_filters(self) -> None:
        command = build_command(film_spec(), Path("out.mp4"), span=Span(120, 240, 30))
        cut = command.index("-ss")
        self.assertEqual(command[cut : cut + 4], ["-ss", "4.000000", "-t", "4.000000"])
        self.assertGreater(cut, command.index("-filter_complex"))
        self.assertNotIn("-ss", build_command(film_spec(), Path("out.mp4")))

    def test_still_has_no_sound_and_no_video_compression(self) -> None:
        command = build_still_command(film_spec(), Span(75, 76, 30), Path("cover.png"), SIZES["4k"])
        joined = " ".join(command)
        for part in ("s=2160x3840", "format=rgb24[vout]", "-ss 2.500000 -frames:v 1"):
            self.assertIn(part, joined)
        for part in ("libx264", "aout", "yuv420p"):
            self.assertNotIn(part, joined)

    def test_logo_input_is_added_only_when_needed(self) -> None:
        self.assertNotIn("-loop", build_command(film_spec(), Path("out.mp4")))
        self.assertIn("-loop", build_command(film_spec(logo="brand/logo.png"), Path("out.mp4")))

    def test_logo_that_ffmpeg_cannot_read_stops_the_render(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            touch(root / "brand/a.png", b"not a picture")
            folder = touch(root / "inputs/logo").parent
            for code in (0, 1):
                failed = mock.patch("subprocess.run", return_value=CompletedProcess([], code))
                with self.subTest(code=code), failed, self.assertRaisesRegex(ValueError, "cannot read the logo a.png"):
                    ffmpeg._save_logo(root / "brand/a.png", folder)


class ProviderTests(unittest.TestCase):
    def test_known_provider_is_returned(self) -> None:
        self.assertEqual(get_provider("ffmpeg").name, "ffmpeg")

    def test_unknown_provider_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown provider 'missing'"):
            get_provider("missing")


if __name__ == "__main__":
    unittest.main()
