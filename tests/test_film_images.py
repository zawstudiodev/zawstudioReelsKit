import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any
from unittest import mock

from reelskit.delivery.profiles import SIZES
from reelskit.delivery.video_input import picture_input
from reelskit.film.ffmpeg import build_command, build_filter_graph
from reelskit.film.images import _bounds, _filters, image_problems, prepare_images
from reelskit.film.spec import FilmSpec, Image
from reelskit.film.validation import validate_film
from support import FONT, film_spec, png_start, scene, touch

LOGO = {"x": 340, "y": 560, "w": 400}


def image(**changes: Any) -> dict[str, Any]:
    return {"file": "badge.png", "x": 100, "y": 200, "w": 300} | changes


def film(*images: dict[str, Any], **changes: Any) -> FilmSpec:
    """Return a film with one scene from 1 to 4 s that shows the images."""
    return film_spec(scenes=[scene(start=1, end=4, images=list(images)) | changes])


class ImageTimeTests(unittest.TestCase):
    def test_image_has_the_time_of_its_scene_or_its_own(self) -> None:
        times: dict[tuple[float, float], dict[str, float]] = {
            (1, 4): {},
            (2, 4): {"start": 2},
            (1, 3): {"end": 3},
            (2, 3): {"start": 2, "end": 3},
        }
        for expected, own in times.items():
            with self.subTest(own):
                shown = film(image(**own)).scenes[0]
                self.assertEqual(shown.time_of(shown.images[0]), expected)

    def test_time_outside_the_scene_names_the_image(self) -> None:
        times = ({"start": 0.5}, "0.5 to 4"), ({"end": 4.5}, "1 to 4.5"), ({"start": 3, "end": 2}, "3 to 2")
        for own, shown in times:
            message = f"image 2: it is shown from {shown} s, but the scene lasts from 1 to 4 s"
            with self.subTest(own), self.assertRaisesRegex(ValueError, message):
                film(image(), image(**own))

    def test_wrong_values_are_named(self) -> None:
        for changes, message in (
            ({"w": 0}, "images item 1: w is 0, it must be at least 1 px"),
            ({"radius": -1}, "images item 1: radius is -1, it cannot be negative"),
            ({"opacity": 1}, "images item 1: unknown fields: opacity"),
        ):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, message):
                film(image(**changes))


class ImageProblemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / FONT)
        touch(self.root / "badge.png", png_start(60, 40))

    def test_picture_that_leaves_the_frame_is_named_with_its_area(self) -> None:
        self.assertEqual(validate_film(film(image(), image(x=0, y=0), image(x=780, y=1720)), self.root), [])
        spec = film(image(), image(x=781), image(y=1721), image(x=-1), image(y=-1))
        frame = "the frame is 1080 x 1920 px"
        self.assertEqual(
            validate_film(spec, self.root),
            [
                f"scene 1, image {number}: badge.png leaves the frame: it covers {place}, {frame}"
                for number, place in (
                    (2, "x 781 to 1081 and y 200 to 400"),
                    (3, "x 100 to 400 and y 1721 to 1921"),
                    (4, "x -1 to 299 and y 200 to 400"),
                    (5, "x 100 to 400 and y -1 to 199"),
                )
            ],
        )

    def test_file_that_is_missing_or_not_a_picture_is_named(self) -> None:
        touch(self.root / "badge.bmp")
        for name, flags in (("still.webp", b"\x10"), ("moving.webp", b"\x12")):
            touch(self.root / name, b"RIFF0000WEBPVP8X0000" + flags + bytes(9))
        names = ("none.png", "badge.png", "badge.bmp", "still.webp", "moving.webp")
        self.assertEqual(
            image_problems(film(*(image(file=name, w=1) for name in names)), self.root),
            [
                "scene 1, image 1: missing image file: none.png (put it in work/assets/photos)",
                "scene 1, image 3: cannot read the size of badge.bmp, save it as PNG, JPEG or WebP",
                "scene 1, image 5: cannot read the animation moving.webp, save it as PNG",
            ],
        )

    def test_turned_picture_covers_more_and_a_circle_does_not(self) -> None:
        for changes, height, expected in (
            ({}, 200, (100, 200, 400, 400)),
            ({"rotate": 90}, 200, (150, 150, 350, 450)),
            ({"rotate": -180}, 200, (100, 200, 400, 400)),
            ({"rotate": 45}, 300, (37, 137, 463, 563)),
            ({"rotate": 45, "radius": 150}, 300, (100, 200, 400, 500)),
            ({"rotate": 45, "radius": 999}, 300, (100, 200, 400, 500)),
        ):
            with self.subTest(changes):
                self.assertEqual(_bounds(Image(**image(**changes)), height), expected)


class ImageFilterTests(unittest.TestCase):
    def test_images_are_drawn_between_the_logo_and_the_text_at_their_own_time(self) -> None:
        shown = {"images": [image(), image(start=2, end=3)], "boxes": [LOGO | {"h": 9, "color": "#ffffff"}]}
        graph = build_filter_graph(film_spec(logo="logo.png", scenes=[scene(start=1, end=4, logo=LOGO) | shown]))
        for number, frames in enumerate(((30, 120), (60, 90))):
            enable = f"gte(n\\,{frames[0]})*lt(n\\,{frames[1]})"
            self.assertIn(f"movie=image0_{number}.png[image0_{number}]", graph)
            self.assertIn(f"[image0_{number}]overlay=x=100+300/2-w/2:y=200:enable={enable}:format=rgb", graph)
        parts = ["drawbox", "[lg0]overlay", "[image0_0]overlay", "[image0_1]overlay", "drawtext"]
        self.assertEqual(sorted(parts, key=graph.index), parts)

    def test_only_the_chosen_changes_are_made(self) -> None:
        plain = _filters(Image(**image()))
        self.assertIn("scale=300:-1", plain)
        for changes, name in (({"radius": 9}, "geq="), ({"rotate": 9}, "rotate="), ({"shadow": True}, "gblur=")):
            with self.subTest(changes):
                self.assertNotIn(name, plain)
                self.assertIn(name, _filters(Image(**image(**changes))))

    def test_layout_grows_with_the_output_size(self) -> None:
        spec = film(image(radius=32, rotate=-5))
        grown = spec.scaled(SIZES["4k"].scale).scenes[0].images[0]
        self.assertEqual((grown.x, grown.y, grown.w, grown.radius, grown.rotate), (200, 400, 600, 64, -5))
        command = build_command(spec, Path("out.mp4"), SIZES["4k"])
        self.assertIn("overlay=x=200+600/2-w/2", command[command.index("-filter_complex") + 1])
        self.assertEqual(film(image(w=1)).scaled(0.1).scenes[0].images[0].w, 1)

    def test_picture_that_ffmpeg_cannot_read_stops_the_render(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, folder = Path(temporary), Path(temporary) / "render"
            touch(root / "photos/a%b.png")
            touch(folder / "placeholder")
            for code in (0, 1):
                failed: CompletedProcess[bytes] = CompletedProcess([], code)
                message = r"scene 1, image 1: cannot read the picture a%b\.png, save it as PNG"
                with (
                    self.subTest(code=code),
                    mock.patch("subprocess.run", return_value=failed) as run,
                    self.assertRaisesRegex(ValueError, message),
                ):
                    prepare_images(film(image(file="photos/a%b.png")), root, folder)
                limited = picture_input(Path("picture"))
                self.assertEqual(run.call_args.args[0][3 : 3 + len(limited)], limited)


if __name__ == "__main__":
    unittest.main()
