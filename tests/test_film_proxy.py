import tempfile
import unittest
import unittest.mock as mock
from dataclasses import replace
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.film import ffmpeg, proxy
from reelskit.film.clips import Part, Source
from reelskit.film.scene import Clip
from reelskit.film.spec import FilmSpec
from reelskit.film.window import Point
from support import film_spec, scene


def source(file: Path, size: tuple[int, int] = (3840, 2160)) -> Source:
    return Source(file, size=size, duration=4)


def film() -> FilmSpec:
    return film_spec(scenes=[scene()])


class ProxyTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.clip = self.root / "a.mp4"
        self.clip.write_bytes(b"picture")

    def test_only_large_clips_with_usual_colors_get_a_copy(self) -> None:
        self.assertTrue(proxy.is_heavy(source(self.clip)))
        self.assertFalse(proxy.is_heavy(source(self.clip, (1920, 1080))))
        hdr = replace(source(self.clip), transfer="smpte2084", primaries="bt2020")
        self.assertFalse(proxy.is_heavy(hdr))

    def test_the_copy_is_named_by_content_and_made_once(self) -> None:
        def make(_: Path, out: Path) -> None:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"light")

        with (
            mock.patch.object(proxy, "_make", side_effect=make) as made,
            mock.patch.object(proxy, "read_source", side_effect=lambda file: source(file, (1920, 1080))),
        ):
            part = Part(Clip(file="a.mp4"), source(self.clip), range(30), points=(Point(0, 2000, 1000),))
            (first, second) = proxy.lightened([part, part], self.root)
            proxy.lightened([part], self.root)
            self.assertEqual(made.call_count, 1)
            self.clip.write_bytes(b"another picture")
            proxy.lightened([part], self.root)
            self.assertEqual(made.call_count, 2)
        self.assertEqual(first.source.file.parent, (self.root / proxy.CACHE).resolve())
        self.assertEqual(second.points, (Point(0, 1000, 500),))

    def test_only_previews_read_light_copies(self) -> None:
        spec = film()
        preview: list[tuple[dict[str, Any], bool]] = [
            ({"quality": QUALITIES["draft"]}, True),
            ({"quality": QUALITIES["standard"], "span": mock.Mock(frames=range(1))}, True),
            *(({"quality": quality}, False) for name, quality in QUALITIES.items() if name != "draft"),
        ]
        for given, light in preview:
            with (
                self.subTest(given=given),
                mock.patch.object(ffmpeg, "_read_parts", side_effect=StopIteration) as read,
                self.assertRaises(StopIteration),
            ):
                ffmpeg.render(spec, self.root, self.root / "o.mp4", SIZES["1080p"], **given)
            self.assertIs(read.call_args.kwargs["light"], light)

    def test_the_final_film_does_not_ask_for_copies(self) -> None:
        with (
            mock.patch.object(proxy, "lightened") as lightened,
            mock.patch("reelskit.film.clips.read_parts", return_value=[]),
        ):
            ffmpeg._read_parts(film(), self.root)
        lightened.assert_not_called()


if __name__ == "__main__":
    unittest.main()
