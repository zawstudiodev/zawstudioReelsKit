import tempfile
import unittest
from pathlib import Path

from reelskit.film.ffmpeg import build_filter_graph
from reelskit.film.validation import validate_film
from support import film_spec, scene, tiny_font, touch

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (300).to_bytes(4) + (200).to_bytes(4) + b"\x00" * 5


def picture(**values: object) -> dict[str, object]:
    return {"file": "a/cup.png", "x": 100, "y": 900, "w": 300} | values


class SceneImagesTests(unittest.TestCase):
    def problems(self, *images: dict[str, object]) -> list[str]:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            spec = film_spec(scenes=[scene(images=list(images))])
            touch(root / spec.font, tiny_font("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ "))
            touch(root / "a/cup.png").write_bytes(PNG)
            return [problem for problem in validate_film(spec, root) if "picture" in problem]

    def test_pictures_inside_the_frame_are_accepted(self) -> None:
        self.assertEqual(self.problems(*(picture(y=200 * number) for number in range(5))), [])

    def test_a_picture_that_leaves_the_frame_is_named(self) -> None:
        found = self.problems(picture(x=900))
        self.assertEqual(len(found), 1)
        self.assertIn("the picture a/cup.png in scene 1 leaves the frame", found[0])

    def test_a_turned_picture_needs_more_room(self) -> None:
        self.assertEqual(self.problems(picture(x=0)), [])
        self.assertIn("turned by 45 degrees", self.problems(picture(x=0, rotate=45))[0])

    def test_a_missing_picture_is_named(self) -> None:
        self.assertIn("missing picture file: a/none.png", self.problems(picture(file="a/none.png"))[0])

    def test_wrong_values_are_refused(self) -> None:
        for values in ({"w": 0}, {"radius": -1}, {"rotate": 400}, {"start": 2, "end": 1}, {"end": 99}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                film_spec(scenes=[scene(images=[picture(**values)])])

    def test_pictures_appear_at_their_own_times_under_the_texts(self) -> None:
        spec = film_spec(scenes=[scene(images=[picture(), picture(start=1, end=2, rotate=10)])])
        graph = build_filter_graph(spec)
        self.assertIn("[pic0_0]overlay=x=100:y=900:format=rgb:enable=", graph)
        self.assertIn("gte(n\\,30)*lt(n\\,60)", graph)
        self.assertLess(graph.index("[pic0_1]overlay"), graph.index("drawtext"))

    def test_shadow_and_corners_are_drawn_once_and_scaled(self) -> None:
        spec = film_spec(scenes=[scene(images=[picture(radius=20, shadow={"x": 8, "y": 10})])])
        graph = build_filter_graph(spec.scaled(2))
        self.assertIn("movie=picture0_0.png,format=rgba,scale=600:-1", graph)
        self.assertIn("min(40\\,min(W\\,H)/2)", graph)
        self.assertIn("[pic0_0s]overlay=x=216:y=1820", graph)

    def test_the_files_need_a_license_like_other_recordings(self) -> None:
        spec = film_spec(scenes=[scene(images=[picture()])])
        self.assertIn("a/cup.png", spec.recordings)


if __name__ == "__main__":
    unittest.main()
