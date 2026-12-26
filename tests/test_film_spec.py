import json
import tempfile
import unittest
from dataclasses import replace
from math import log10
from pathlib import Path
from typing import Any

from reelskit.delivery.profiles import PLATFORMS
from reelskit.film.spec import Clip, FilmSpec, GuidedClip, PlacedLayout, Scene, load_spec
from reelskit.schema import SpecError
from reelskit.standards import MAX_CURSOR_SCALE
from support import FONT, SCREEN, film_spec, scene, touch, zoom_point

BLURRED = {"file": "b.mp4", "fit": "contain", "fill": "blur"}


class FilmSpecTests(unittest.TestCase):
    def test_missing_fields_are_named(self) -> None:
        with self.assertRaisesRegex(ValueError, "background, font, scenes"):
            FilmSpec.from_dict({"duration_s": 5, "fps": 30, "size": [1080, 1920]})

    def test_unknown_scene_field_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "scenes item 1: unknown fields: speed"):
            film_spec(scenes=[scene(speed=2)])

    def test_scene_rejects_bad_times_and_colors(self) -> None:
        with self.assertRaises(ValueError):
            Scene(start=5, end=2, text="x")
        with self.assertRaises(ValueError):
            Scene(start=0, end=2, text="x", color="red")

    def test_only_a_scene_with_a_clip_or_a_layout_can_go_without_text(self) -> None:
        clip = {"file": "clip.mp4"}
        shown = film_spec(scenes=[{"start": 0, "end": 2, "clip": clip}]).scenes[0]
        self.assertEqual((shown.text, shown.lines, shown.blocks), ("", [], ()))
        empty: tuple[dict[str, Any], ...] = ({}, {"text": " \n"}, {"texts": []})
        for wrong in empty:
            with (
                self.subTest(wrong),
                self.assertRaisesRegex(
                    ValueError, "text cannot be empty, only a scene with a clip or a layout can go without it"
                ),
            ):
                film_spec(scenes=[{"start": 0, "end": 2} | wrong])
        with self.assertRaisesRegex(ValueError, "scene 'clip.mp4': start must be lower than end"):
            film_spec(scenes=[{"start": 2, "end": 1, "clip": clip}])
        with self.assertRaisesRegex(ValueError, "unknown align 'up'"):
            film_spec(scenes=[{"start": 0, "end": 2, "clip": clip, "align": "up"}])

    def test_wrong_clip_values_are_named(self) -> None:
        for field, value, message in (
            ("from_s", -1, "from_s cannot be negative"),
            ("fit", "fill", "fit must be cover, contain, zoom or follow, not 'fill'"),
            ("volume", 1.1, "volume must be from 0"),
            ("volume", -0.1, "volume must be from 0"),
            ("speed", 2, "unknown fields: speed"),
            ("focus", [0.5, 1.1], "focus must be two shares of the picture from 0 to 1, for example"),
            ("focus", [-0.1, 0.5], "focus must be two shares of the picture from 0 to 1, for example"),
            ("focus", [0.5], "focus"),
        ):
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, message):
                film_spec(scenes=[scene(clip={"file": "clip.mp4", field: value})])
        with self.assertRaisesRegex(ValueError, "from_s: only for a video, not for a picture"):
            film_spec(scenes=[scene(clip={"file": "wall.JPG", "from_s": 1})])

    def test_loudest_sound_of_the_film_sets_its_loudness(self) -> None:
        for audio, volumes, loudest in (
            (None, (), 1),
            (None, (0, 0), 1),
            (None, (0, 0.2), 0.2),
            (0.5, (0,), 0.5),
            (0.1, (0.3, 0.2), 0.3),
            (0.5, (1,), 1),
        ):
            with self.subTest(audio=audio, volumes=volumes):
                scenes = [scene(clip={"file": "clip.mp4", "volume": volume}) for volume in volumes]
                own = {"audio": {"file": "song.mp3", "volume": audio}} if audio else {}
                spec = film_spec(scenes=[scene(), *scenes], **own)
                self.assertAlmostEqual(spec.expected_lufs, -14 + 20 * log10(loudest))

    def test_box_color_must_be_hex(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid box color"):
            film_spec(scenes=[scene(boxes=[{"x": 0, "y": 0, "w": 1, "h": 1, "color": "blue"}])])

    def test_main_and_scene_fonts_are_mapped_once(self) -> None:
        bold = scene(font="fonts/Bold.ttf")
        spec = film_spec(scenes=[bold, bold, scene()])
        self.assertEqual(spec.fonts, {FONT: "font0.ttf", "fonts/Bold.ttf": "font1.ttf"})
        texts = {"start": 0, "end": 2, "texts": [{"text": "A"}, {"text": "B", "font": "fonts/Bold.ttf"}]}
        self.assertEqual(film_spec(scenes=[texts]).fonts, spec.fonts)


class TextsTests(unittest.TestCase):
    def test_each_text_keeps_its_own_style_and_start(self) -> None:
        texts = [{"text": "A", "size": 40, "align": "left", "y": 300}, {"text": "B", "color": "#2563EB", "start": 2.5}]
        first, second = film_spec(scenes=[{"start": 2, "end": 5, "texts": texts}]).scenes[0].blocks
        self.assertEqual(
            (first.text, first.start, first.end, first.size, first.align, first.y), ("A", 2, 5, 40, "left", 300)
        )
        self.assertEqual(
            (second.text, second.start, second.end, second.size, second.color), ("B", 2.5, 5, 96, "#2563EB")
        )

    def test_texts_are_named_after_their_scene(self) -> None:
        several = {"start": 0, "end": 2, "texts": [{"text": "B"}, {"text": "C"}]}
        blocks = film_spec(scenes=[scene(), several]).blocks
        self.assertEqual(
            {name: block.text for name, block in blocks.items()},
            {"scene 1": "A", "scene 2, text 1": "B", "scene 2, text 2": "C"},
        )

    def test_wrong_texts_are_explained(self) -> None:
        time = "the time of the scene"
        for changes, message in (
            ({"text": "A"}, "text: not used with texts, each of the texts has its own"),
            ({"size": 40, "align": "left"}, "size, align: not used with texts, each of the texts has its own"),
            ({"texts": []}, "text cannot be empty"),
            ({"texts": [{"text": "A"}, {"text": ""}]}, "texts item 2: text cannot be empty"),
            ({"texts": [{"text": "A", "end": 1}]}, "texts item 1: unknown fields: end"),
            ({"texts": [{"text": "A", "color": "red"}]}, "text 1: invalid color: red"),
            (
                {"texts": [{"text": "A", "start": 0.5}]},
                f"text 1: start is 0.5, it must be from 1 s and before 4 s, {time}",
            ),
            (
                {"texts": [{"text": "A"}, {"text": "B", "start": 4}]},
                f"text 2: start is 4, it must be from 1 s and before 4 s, {time}",
            ),
        ):
            with self.subTest(message), self.assertRaises(SpecError) as caught:
                film_spec(scenes=[scene(), {"start": 1, "end": 4, "texts": [{"text": "A"}]} | changes])
            self.assertIn(f"scenes item 2: {message}", str(caught.exception))

    def test_every_text_grows_with_the_output_size(self) -> None:
        texts = [{"text": "A", "size": 40, "y": 300, "line_height": 1.5}, {"text": "B", "place": "top"}]
        spec = film_spec(scenes=[{"start": 0, "end": 2, "texts": texts}, scene()]).scaled(2)
        shown = [(block.size, block.top, block.line_height) for block in spec.blocks.values()]
        self.assertEqual(shown, [(80, 600, 1.5), (192, 576, 1.2), (192, 1720, 1.2)])


class PlaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        film: dict[str, Any] = {"duration_s": 2, "fps": 30, "size": [1080, 1920], "background": "#000000", "font": FONT}
        places = [{"text": "A", "size": 100, "place": place} for place in ("top", "middle", "lower-third")]
        film["scenes"] = [{"start": 0, "end": 2, "texts": places}, places[2] | {"start": 0, "end": 2}]
        touch(self.data / "film.json", json.dumps(film).encode())

    def tops(self) -> list[int]:
        return [block.top for block in load_spec(self.data / "film.json").blocks.values()]

    def test_places_follow_the_platform_of_the_project(self) -> None:
        shared = [288, 708, 1128, 1128]
        self.assertEqual(self.tops(), shared)
        for reel, expected in (
            ({"platform": "tiktok"}, [240, 690, 1140, 1140]),
            ({"platform": "instagram"}, [269, 699, 1128, 1128]),
            ({"platform": "all"}, shared),
            ({}, shared),
            ({"platform": "cinema"}, shared),
            ({"platform": ["tiktok"]}, shared),
        ):
            with self.subTest(reel):
                touch(self.data / "reel.json", json.dumps(reel).encode())
                self.assertEqual(self.tops(), expected)

    def test_every_text_that_does_not_fit_in_its_place_is_named(self) -> None:
        tall = {"text": "\n".join("A" * 9), "size": 100, "place": "top"}
        times = {"start": 0, "end": 2}
        with self.assertRaises(SpecError) as caught:
            film_spec(scenes=[tall | times, times | {"texts": [{"text": "B"}, tall]}])
        advice = "use fewer lines, a smaller size or y instead of place"
        problem = f"the text is 1080 px high, but the apps leave only 960 px uncovered, {advice}"
        self.assertEqual(
            caught.exception.problems, [f"film.json: scene 1: {problem}", f"film.json: scene 2, text 2: {problem}"]
        )

    def test_volume_lowers_the_film_only_when_it_has_one_sound(self) -> None:
        quiet, full = {"file": "a.wav", "volume": 0.5}, {"file": "b.wav"}
        for sounds, expected in (
            ({}, -14),
            ({"audio": quiet}, -20.02),
            ({"voice": quiet}, -20.02),
            ({"music": quiet}, -20.02),
            ({"voice": full, "music": quiet}, -14),
            ({"voice": quiet, "music": full}, -14),
        ):
            with self.subTest(sounds=sounds):
                spec = film_spec(**sounds)
                self.assertEqual(spec.sounds.keys(), sounds.keys())
                self.assertAlmostEqual(spec.expected_lufs, expected, places=2)
                quieter = scene(clip={"file": "clip.mp4", "volume": 0.2})
                with_clip = film_spec(scenes=[quieter], **sounds).expected_lufs
                self.assertAlmostEqual(with_clip, expected if sounds else -27.98, places=2)

    def test_recordings_are_the_clips_and_every_sound(self) -> None:
        sounds = {name: {"file": f"{name}.mp4"} for name in ("audio", "voice", "music")}
        spec = film_spec(scenes=[scene(), scene(clip={"file": "clip.mp4"})], **sounds)
        self.assertEqual(spec.recordings, ["clip.mp4", "audio.mp4", "voice.mp4", "music.mp4"])

    def test_picture_behind_a_clip_is_a_recording_too(self) -> None:
        clip = {"file": "clip.mp4", "fit": "contain", "fill": "image", "fill_image": "wall.jpg"}
        self.assertEqual(film_spec(scenes=[scene(clip=clip)]).recordings, ["clip.mp4", "wall.jpg"])


class LayoutTests(unittest.TestCase):
    def film(self, **fields: Any) -> FilmSpec:
        layout = {"name": "top-bottom", "slots": [{"file": "a.mp4"}, {"file": "b.jpg"}]}
        return film_spec(scenes=[scene(start=1, end=5, layout=layout | fields)])

    def test_places_follow_the_platform_and_the_output_size(self) -> None:
        spec = self.film(radius=30, border=6)
        for platform, factor, expected in (
            ("all", 1, ([288, 776], 30, 6)),
            ("tiktok", 1, ([240, 758], 30, 6)),
            ("all", 2 / 3, ([192, 517], 20, 4)),
        ):
            with self.subTest(platform=platform, factor=factor):
                shown = replace(spec, scenes=(spec.scenes[0].placed(PLATFORMS[platform]),)).scaled(factor)
                layout = shown.scenes[0].layout
                assert isinstance(layout, PlacedLayout)
                tops = [window.y for window in layout.stages[0].windows]
                self.assertEqual((tops, layout.radius, layout.border), expected)

    def test_wrong_layouts_are_explained(self) -> None:
        for message, fields in (
            ("layout: the number of slots is 1, the layout needs 2", {"slots": [{"file": "a.mp4"}]}),
            ("layout: slots item 2: fit must be cover", {"slots": [{"file": "a.mp4"}, {"file": "b.mp4", "fit": "x"}]}),
            ("layout: slot 2: fill: not used in", {"slots": [{"file": "a.mp4"}, BLURRED]}),
            ("layout: invalid border_color: white", {"border_color": "white"}),
            ("layout: invalid fill_color: red", {"fill": "color", "fill_color": "red"}),
            ("layout: changes item 1: unknown layout 'grid'", {"changes": [{"start": 2, "name": "grid"}]}),
            ("change 1 of the layout lasts from 4.8 to 5.3 s", {"changes": [{"start": 4.8, "name": "top-bottom"}]}),
        ):
            with self.subTest(message), self.assertRaisesRegex(ValueError, f"scenes item 1: {message}"):
                self.film(**fields)
        with self.assertRaisesRegex(ValueError, "clip: not used with a layout, put it in one of the slots"):
            layout = {"name": "top-bottom", "slots": [{"file": "a.mp4"}, {"file": "b.mp4"}]}
            film_spec(scenes=[scene(clip={"file": "c.mp4"}, layout=layout)])

    def test_every_file_and_volume_of_a_layout_counts(self) -> None:
        slots = [{"file": "a.mp4", "volume": 0.5}, {"file": "b.jpg"}]
        spec = self.film(slots=slots, fill="image", fill_image="wall.jpg")
        self.assertEqual(spec.recordings, ["a.mp4", "wall.jpg", "b.jpg"])
        self.assertAlmostEqual(spec.expected_lufs, -14 + 20 * log10(0.5))
        self.assertEqual([clip.is_picture for clip in spec.scenes[0].clips], [False, True])


class CameraTests(unittest.TestCase):
    def test_single_clip_gets_one_slot_as_large_as_the_frame(self) -> None:
        spec = film_spec(scenes=[scene(y=300, clip={"file": SCREEN, "fit": "zoom", "volume": 0.5})])
        shown = spec.scaled(2 / 3).scenes[0]
        assert isinstance(shown.layout, PlacedLayout)
        window = shown.layout.stages[0].windows[0]
        self.assertEqual((window.x, window.y, window.w, window.h, window.aim), (0, 0, 720, 1280, 512))
        self.assertEqual((shown.clip, [clip.volume for clip in shown.clips], shown.text), (None, [0.5], "A"))
        self.assertEqual(spec.recordings, [SCREEN])

    def test_wrong_values_of_a_camera_are_explained(self) -> None:
        for message, fields in (
            ("focus: not used with the fit zoom, its points are in zoom.json", {"focus": [0.5, 0.5]}),
            ("cursor_scale must be from 1 to 8", {"cursor_scale": 0.5}),
            ("cursor_scale must be from 1 to 8", {"cursor_scale": MAX_CURSOR_SCALE + 1}),
            ("invalid ring_color: yellow", {"ring_color": "yellow"}),
            (
                "ring_color, cursor_scale: only for a clip with the fit zoom, not cover",
                {"fit": "cover", "ring_color": "#FFFFFF", "cursor_scale": 2},
            ),
            ("y: only for a clip with the fit contain, not zoom", {"y": 300}),
            (
                "focus: not used with the fit follow, its points are in reframe.json",
                {"fit": "follow", "focus": [0.5, 0.5]},
            ),
            (
                "fit follow: only for a video, show the subject of a picture with cover and focus",
                {"fit": "follow", "file": "face.png"},
            ),
            ("cursor_scale: only for a clip with the fit zoom, not follow", {"fit": "follow", "cursor_scale": 2}),
        ):
            with self.subTest(message), self.assertRaisesRegex(ValueError, f"scenes item 1: clip: {message}"):
                film_spec(scenes=[scene(clip={"file": SCREEN, "fit": "zoom"} | fields)])

    def test_points_are_read_only_for_a_camera(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        film = folder / "film.json"
        zoom = {"clips": [{"file": SCREEN, "points": [zoom_point(1)]}]}
        touch(folder / "zoom.json", json.dumps(zoom).encode())
        path = {"clips": [{"file": "other.mp4", "points": [{"time": 3, "x": 0.5, "y": 0.5}]}]}
        touch(folder / "reframe.json", json.dumps(path).encode())

        def clips(*fits: str) -> list[Clip]:
            scenes = [
                scene(clip={"file": file, "fit": fit}) for file, fit in zip((SCREEN, "other.mp4"), fits, strict=True)
            ]
            data = {"duration_s": 4, "size": [1080, 1920], "background": "#000000", "font": FONT, "scenes": scenes}
            touch(film, json.dumps(data).encode())
            return [clip for shown in load_spec(film).scenes for clip in shown.clips]

        first, second = clips("zoom", "zoom")
        self.assertEqual((type(first), type(second)), (GuidedClip, Clip))
        self.assertEqual(isinstance(first, GuidedClip) and first.guide.points[0].time, 1)
        follower = clips("zoom", "follow")[1]
        self.assertEqual(isinstance(follower, GuidedClip) and follower.guide.points[0].time, 3)
        touch(folder / "zoom.json", b"{")
        with self.assertRaisesRegex(ValueError, r"zoom\.json"):
            clips("zoom", "cover")
        self.assertEqual([clip.fit for clip in clips("cover", "contain")], ["cover", "contain"])


if __name__ == "__main__":
    unittest.main()
