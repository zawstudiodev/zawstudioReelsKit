import json
import math
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any
from unittest import mock

from reelskit.delivery.video_input import picture_input, video_input
from reelskit.film import clips
from reelskit.film.clip_chain import to_bt709
from reelskit.film.clips import (
    Part,
    Source,
    chains,
    clip_notes,
    clip_problems,
    inputs,
    layers,
    read_source,
    scaled,
    sound_tracks,
)
from reelskit.film.spec import Clip, FilmSpec
from reelskit.film.validation import validate_film
from reelskit.sound.loudness import Loudness
from support import FONT, SCREEN, film_spec, scene, touch, zoom_point, zoomed_film

CLIP = "work/assets/video/clip.mp4"
PICTURE = {"codec_type": "video", "width": 1920, "height": 1080, "disposition": {"attached_pic": 0}}
SOUND = {"codec_type": "audio", "disposition": {"attached_pic": 0}}
HDR = {"color_space": "bt2020nc", "color_primaries": "bt2020", "color_transfer": "arib-std-b67"}


def answer(*streams: dict[str, Any], **container: str) -> str:
    return json.dumps({"streams": streams, "format": container})


def source(**changes: Any) -> Source:
    facts: dict[str, Any] = {"file": Path("clip.mp4"), "size": (1920, 1080), "duration": 10, "shape": 16 / 9}
    return Source(**facts | changes)


def part(frames: range = range(60), video: Source | None = None, **clip: Any) -> Part:
    return Part(Clip(CLIP, **clip), video or source(), frames)


def clip_film(**clip: Any) -> FilmSpec:
    return film_spec(scenes=[{"start": 0, "end": 4, "clip": {"file": CLIP} | clip}])


def layout_film(second: dict[str, Any] | None = None, **layout: Any) -> FilmSpec:
    slots = [{"file": CLIP}, {"file": CLIP} | (second or {})]
    return film_spec(scenes=[{"start": 0, "end": 4, "layout": {"name": "top-bottom", "slots": slots} | layout}])


class ToolTestCase(unittest.TestCase):
    """The answers of ffmpeg and ffprobe are replaced, so the tests run without them."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / FONT)
        self.which = self.enterContext(mock.patch("shutil.which", return_value="tool"))
        self.process = self.enterContext(mock.patch("subprocess.run", side_effect=self.run_tool))
        self.answers = [answer(PICTURE | {"duration": "10"})]
        self.filters = " ... zscale V->V text\n ... tonemap V->V text\n"
        self.code = 0

    def run_tool(self, command: list[str], **_: object) -> CompletedProcess[str]:
        if "-filters" in command:
            return CompletedProcess(command, 0, self.filters, "")
        return CompletedProcess(command, self.code, self.answers.pop(0) if self.answers else "", "")


class SourceTests(ToolTestCase):
    def read(self, *answers: str) -> Source:
        self.answers = list(answers)
        return read_source(Path("clip.mp4"))

    def test_picture_color_and_sound_are_read(self) -> None:
        phone = self.read(answer(PICTURE | HDR | {"duration": "10.5"}, SOUND, duration="11"))
        self.assertEqual((phone.size, phone.duration, phone.has_sound, phone.is_hdr), ((1920, 1080), 10.5, True, True))
        plain = self.read(answer(PICTURE | {"color_space": "unknown", "color_transfer": "bt709"}, duration="3"))
        self.assertEqual((plain.matrix, plain.transfer, plain.primaries), (None, "bt709", None))
        self.assertEqual((plain.duration, plain.has_sound, plain.has_wide_colors), (3, False, False))

    def test_length_counts_from_the_start_of_the_file(self) -> None:
        late = PICTURE | {"start_time": "1.5", "duration": "4"}
        self.assertEqual(self.read(answer(late, SOUND, start_time="1.4", duration="6")).duration, 4.1)

    def test_missing_length_is_the_time_of_the_last_frame(self) -> None:
        self.assertEqual(self.read(answer(PICTURE), "0.000000\n2.000000,\nN/A\n1.966000\n").duration, 2)
        self.assertEqual(self.read(answer(PICTURE), "").duration, 0)

    def test_cover_of_a_song_is_not_a_video(self) -> None:
        cover = PICTURE | {"disposition": {"attached_pic": 1}}
        with self.assertRaisesRegex(ValueError, r"clip\.mp4 has no picture, it is not a video"):
            self.read(answer(SOUND, cover, duration="60"))

    def test_shape_is_the_one_that_a_player_shows(self) -> None:
        turned = {"side_data_list": [{"rotation": -90}]}
        for facts, shape in (
            ({}, 16 / 9),
            (turned, 9 / 16),
            ({"side_data_list": [{"rotation": 180}, {}]}, 16 / 9),
            ({"width": 1440, "sample_aspect_ratio": "4:3"}, 16 / 9),
            ({"sample_aspect_ratio": "0:1"}, 16 / 9),
        ):
            with self.subTest(facts):
                self.assertAlmostEqual(self.read(answer(PICTURE | {"duration": "1"} | facts)).shape, shape)

    def test_picture_has_no_end(self) -> None:
        self.answers = [answer(PICTURE)]
        self.assertEqual(read_source(self.root / "wall.jpg").duration, math.inf)

    def test_damaged_file_is_named(self) -> None:
        self.code = 1
        with self.assertRaisesRegex(ValueError, r"cannot read clip\.mp4, it is damaged, not fully copied or not a"):
            self.read("")
        self.code, self.answers = 0, [answer(PICTURE | {"width": 0, "height": 0})]
        with self.assertRaisesRegex(ValueError, r"cannot read wall\.png, it is damaged, not fully copied or not a pic"):
            read_source(Path("wall.png"))


class PictureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(mock.patch("shutil.which", return_value="ffprobe"))

    def chain(self, item: Part, fps: int = 30) -> str:
        return chains([item], 0, (1080, 1920), fps)[0]

    def test_reading_starts_a_moment_before_the_part(self) -> None:
        for from_s, options in ((0, []), (1.5, []), (3.25, ["-noaccurate_seek", "-ss", "2.250000"])):
            with self.subTest(from_s=from_s):
                self.assertEqual(inputs([part(from_s=from_s)]), [*options, *video_input(Path("clip.mp4"))])

    def test_part_fills_the_frames_of_its_scene(self) -> None:
        for from_s, fps, shift in ((0, 30, "+0.006667"), (1.5, 50, "-1.496000"), (3.25, 25, "-0.992000")):
            with self.subTest(from_s=from_s, fps=fps):
                graph = self.chain(part(range(30, 90), from_s=from_s), fps)
                self.assertTrue(graph.startswith(f"[0:V:0]setpts=PTS{shift}/TB,fps={fps}:start_time=0,"), graph)
                place = "tpad=stop=-1:stop_mode=clone,trim=end_frame=60,setpts=PTS+30[clip0]"
                self.assertTrue(graph.endswith(f",{place}"), graph)

    def test_cover_is_cropped_and_contain_keeps_the_whole_picture(self) -> None:
        cover, contain = (self.chain(part(fit=fit)) for fit in ("cover", "contain"))
        self.assertIn("scale=w=max(1080\\,round(1920*dar)):h=max(1920\\,round(1080/dar)):", cover)
        self.assertIn("crop=1080:1920", cover)
        self.assertIn("scale=w=min(1080\\,round(1920*dar)):h=min(1920\\,round(1080/dar)):", contain)
        self.assertNotIn("crop", contain)

    def test_crop_keeps_the_focus_point(self) -> None:
        self.assertIn(
            "crop=1080:1920:x=clip(0.2*iw-ow/2\\,0\\,iw-ow):y=clip(0.5*ih-oh/2\\,0\\,ih-oh)",
            self.chain(part(focus=(0.2, 0.5))),
        )

    def test_picture_is_read_as_a_picture(self) -> None:
        wall = Path("wall.png")
        item = Part(Clip(wall.as_posix()), source(file=wall, duration=math.inf), range(60))
        self.assertEqual(inputs([item]), picture_input(wall))

    def test_clip_with_its_own_place_is_not_higher_than_the_space_below_it(self) -> None:
        for fill in (None, "blur"):
            with self.subTest(fill=fill):
                graph = self.chain(part(fit="contain", fill=fill, y=1400))
                self.assertIn("scale=w=min(1080\\,round(520*dar)):h=min(520\\,round(1080/dar)):", graph)

    def test_filled_clip_covers_the_frame_and_another_one_stands_at_its_place(self) -> None:
        clip_parts = [part(), part(fit="contain", y=640), part(fit="contain", fill="blur", y=640)]
        tops = [layer.split(":")[1] for layer in layers(clip_parts)]
        self.assertEqual(tops, ["y=(H-h)/2", "y=640", "y=0"])
        blurred = self.chain(clip_parts[2])
        self.assertIn("overlay=x=(W-w)/2:y=640:", blurred)
        self.assertTrue(blurred.endswith("trim=end_frame=60,setpts=PTS+0[clip0]"), blurred)

    def test_clip_moves_with_the_size_of_the_render(self) -> None:
        spec = film_spec(scenes=[scene(), scene(clip={"file": CLIP, "fit": "contain", "y": 640})])
        shown = scaled([part(fit="contain", y=640)], spec.scaled(2))
        self.assertEqual(layers(shown), ["[clip0]overlay=x=(W-w)/2:y=1280:eof_action=pass:format=rgb"])

    def test_missing_color_tags_follow_the_kind_of_the_video(self) -> None:
        for size, matrix in (
            ((1024, 576), "smpte170m"),
            ((576, 1024), "smpte170m"),
            ((1279, 576), "smpte170m"),
            ((1280, 576), "bt709"),
            ((1024, 577), "bt709"),
            ((1080, 1920), "bt709"),
        ):
            with self.subTest(size=size):
                tags = f"setparams=colorspace={matrix}:color_primaries=bt709:color_trc=bt709,"
                self.assertIn(tags, self.chain(part(video=source(size=size))))
        hdr = self.chain(part(video=source(size=(640, 360), transfer="smpte2084")))
        self.assertIn("setparams=colorspace=bt2020nc:color_primaries=bt2020,", hdr)
        stated = source(matrix="bt709", primaries="bt709", transfer="bt709")
        self.assertNotIn("setparams", self.chain(part(video=stated)))

    def test_colors_are_converted_before_the_picture_is_scaled(self) -> None:
        graph = self.chain(part(video=source(transfer="arib-std-b67")))
        steps = [graph.index(name) for name in (",fps=", ",setparams=", ",tonemap=", ",scale=", ",crop=", ",tpad=")]
        self.assertEqual(steps, sorted(steps))
        self.assertIn(",".join(to_bt709(is_hdr=True)), graph)

    def test_only_hdr_is_tone_mapped(self) -> None:
        wide = self.chain(part(video=source(primaries="smpte432")))
        self.assertIn("zscale=p=bt709", wide)
        self.assertNotIn("tonemap", wide)
        self.assertNotIn("zscale", self.chain(part()))

    def test_clips_are_numbered_after_the_other_inputs(self) -> None:
        graphs = chains([part(), part()], 1, (1080, 1920), 30)
        self.assertEqual([graph[:8] for graph in graphs], ["[1:V:0]s", "[2:V:0]s"])
        self.assertEqual([graph[-7:] for graph in graphs], ["[clip0]", "[clip1]"])

    def test_clip_of_a_layout_is_painted_where_its_slot_is(self) -> None:
        for fill, corners in ((None, ["x=0:y=288", "x=0:y=776"]), ("blur", ["x=(W-w)/2:y=0", "x=0:y=776"])):
            with self.subTest(fill=fill):
                spec = layout_film(fill=fill)
                parts = scaled([part(), part()], spec)
                self.assertEqual([layer.split("overlay=")[1].rsplit(":", 2)[0] for layer in layers(parts)], corners)
                graphs = chains(parts, 0, spec.size, spec.fps)
                self.assertEqual(["gblur" in graph for graph in graphs], [bool(fill), False])

    def test_slot_can_take_the_shape_of_its_picture(self) -> None:
        views = [item.view for item in scaled([part(), part()], layout_film({"fit": "contain"}))]
        self.assertEqual([view and view.outline for view in views], [(0, 288, 1080, 472), (120, 776, 839, 472)])

    def test_camera_moves_over_the_picture_before_the_slot_is_cut(self) -> None:
        clip = {"file": SCREEN, "fit": "zoom", "ring_color": "#FF0000", "cursor_scale": 2, "from_s": 1}
        marks = [{"time": 2, "x": 0.5, "y": 0.5}]
        film = zoomed_film({"start": 0, "end": 4, "clip": clip}, points=[zoom_point(2)], clicks=marks, cursor=marks)
        with mock.patch("reelskit.film.clips.read_source", return_value=source()):
            parts = clips.read_parts(film, Path())
        graph = chains(parts, 0, film.size, film.fps)[0]
        order = ["movie=ring0.png", "movie=cursor0.png", "perspective=", "[canvas0][picture0]"]
        self.assertEqual(sorted(order, key=graph.index), order)
        self.assertIn("(1080.000000)/2-0*w", graph)
        self.assertEqual(list(clips.masks(parts)), ["ring0.png", "cursor0.png"])

    def test_marks_fit_a_video_that_the_player_turns(self) -> None:
        film = zoomed_film({"start": 0, "end": 4, "clip": {"file": SCREEN, "fit": "zoom"}}, points=[zoom_point(2)])
        for shape, size in ((9 / 16, (1080, 1920)), (16 / 9, (1920, 1080))):
            with (
                self.subTest(shape=shape),
                mock.patch("reelskit.film.clips.read_source", return_value=source(shape=shape)),
            ):
                pointer = clips.read_parts(film, Path())[0].pointer
                self.assertEqual(pointer and pointer.size, size)

    def test_masks_are_named_after_their_clips(self) -> None:
        self.assertEqual(clips.masks(scaled([part(), part()], layout_film())), {})
        rounded = clips.masks(scaled([part(), part()], layout_film(radius=20, border=4)))
        self.assertEqual(list(rounded), ["slot0.png", "inside0.png", "slot1.png", "inside1.png"])


class SoundTests(unittest.TestCase):
    def tracks(self, loudness: float, *parts: Part) -> list[str]:
        measured = Loudness(loudness, -3, 1, -30, 0)
        with (
            mock.patch("reelskit.film.clips.save_sound") as self.saved,
            mock.patch("reelskit.film.soundtrack.analyse", return_value=measured),
            mock.patch("reelskit.film.soundtrack._length", return_value=2),
        ):
            return [track.filters for track in sound_tracks(parts, 30, -14, Path("sound"))]

    def test_muted_clips_and_scenes_without_a_frame_have_no_track(self) -> None:
        self.assertEqual(self.tracks(-20, part(), part(range(3, 3), volume=1)), [])

    def test_sound_starts_with_its_scene_after_its_volume(self) -> None:
        filters = self.tracks(-20, part(), part(range(45, 105), from_s=1, volume=0.2))[0]
        self.assertIn("loudnorm=I=-14:", filters)
        self.assertLess(filters.index("volume=0.2"), filters.index("adelay=72000S:all=1"))
        arguments = self.saved.call_args.args[0]
        cut = ["-ss", "1.000000", "-t", "2.000000", *video_input(Path("clip.mp4"))]
        self.assertEqual(arguments[: len(cut)], cut)

    def test_sound_follows_the_time_stamps_of_the_clip(self) -> None:
        self.tracks(-20, part(volume=1))
        self.assertTrue(self.saved.call_args.args[0][-1].startswith("aresample=48000:async=1000:first_pts=0,"))

    def test_sound_of_a_short_scene_is_long_enough_to_be_measured(self) -> None:
        self.tracks(-20, part(range(3), volume=1))
        self.assertIn("apad=whole_dur=0.500000", self.saved.call_args.args[0][-1])

    def test_silent_part_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, r"the used part of clip\.mp4 is silent, set its volume to 0"):
            self.tracks(-math.inf, part(volume=1))


class ProblemTests(ToolTestCase):
    def problems(self, spec: FilmSpec, *, present: bool = True) -> list[str]:
        if present:
            touch(self.root / CLIP)
        return validate_film(spec, self.root)

    def test_clip_shorter_than_its_scene_is_reported_with_both_lengths(self) -> None:
        self.assertEqual(
            self.problems(clip_film(from_s=7.65)),
            [
                f"scene 1: the clip {CLIP} is shorter than its scene: 2.35 s are left after from_s 7.65, the scene "
                "lasts 4 s. Shorten the scene, lower from_s or use a longer clip"
            ],
        )
        self.answers = [answer(PICTURE | {"duration": "10"})]
        self.assertIn("0.00 s are left after from_s 99", self.problems(clip_film(from_s=99))[0])

    def test_clip_may_end_one_frame_early(self) -> None:
        for duration, count in (("4", 0), ("3.966667", 0), ("3.96", 1)):
            with self.subTest(duration):
                self.answers = [answer(PICTURE | {"duration": duration})]
                self.assertEqual(len(self.problems(clip_film())), count)

    def test_missing_and_damaged_files_are_named(self) -> None:
        message = f"scene 1: missing clip file: {CLIP} (put it in work/assets/video)"
        self.assertEqual(self.problems(clip_film(), present=False), [message])
        self.code = 1
        self.assertIn("scene 1: cannot read clip.mp4", self.problems(clip_film())[0])

    def test_place_and_image_of_a_fill_are_checked_with_the_scene(self) -> None:
        fill = {"fit": "contain", "fill": "image", "fill_image": "work/assets/photos/wall.jpg", "y": 1800}
        self.assertEqual(
            self.problems(clip_film(**fill)),
            [
                "scene 1: the y of the clip is 1800, it must be from 0 to 1720 px",
                "scene 1: missing fill image: work/assets/photos/wall.jpg (put it in work/assets/photos)",
            ],
        )

    def test_problems_of_a_layout_name_the_slot(self) -> None:
        self.answers = [answer(PICTURE | {"duration": "3"})]
        places = [{"x": 0, "y": 0, "w": 90, "h": 600}, {"x": 0, "y": 700, "w": 600, "h": 600}]
        spec = layout_film({"file": "wall.webp"}, name=None, places=places)
        self.assertEqual(
            self.problems(spec),
            [
                f"scene 1, slot 1: the clip {CLIP} is shorter than its scene: 3.00 s are left after from_s 0, the "
                "scene lasts 4 s. Shorten the scene, lower from_s or use a longer clip",
                "scene 1, slot 2: missing clip file: wall.webp (put it in work/assets/photos)",
                "scene 1: slot 1 is 90 x 600 px at x 0 and y 0, each side must be at least 100 px",
            ],
        )

    def test_slot_with_a_shadow_can_wait_below_the_frame(self) -> None:
        self.answers = [answer(PICTURE | {"duration": "10"})] * 2
        spec = layout_film(shadow=20, changes=[{"start": 1, "name": "window"}])
        self.assertEqual(self.problems(spec), [])

    def test_problems_of_a_camera_are_named(self) -> None:
        missing = "no points for {} in data/zoom.json, write them by hand or take them from a click log: reels zoom"
        spec = clip_film(fit="zoom")
        self.assertEqual(self.problems(spec), [f"scene 1: {missing.format(CLIP)} <project>"])
        late = zoomed_film(
            {"start": 0, "end": 4, "clip": {"file": CLIP, "fit": "zoom"}}, file=CLIP, points=[zoom_point(99)]
        )
        self.answers = [answer(PICTURE | {"duration": "10"})]
        self.assertRegex("".join(self.problems(late)), "^scene 1: point 1 of .+ is at 99 s, after the end of the video")
        self.which.return_value = None
        self.assertEqual(self.problems(late), [])
        self.assertEqual(self.problems(spec), [f"scene 1: {missing.format(CLIP)} <project>"])

    def test_volume_needs_a_clip_with_sound(self) -> None:
        self.assertEqual(
            self.problems(clip_film(volume=0.5)), [f"scene 1: the clip {CLIP} has no sound, set its volume to 0"]
        )
        self.answers = [answer(PICTURE | {"duration": "10"}, SOUND)]
        self.assertEqual(self.problems(clip_film(volume=0.5)), [])

    def test_hdr_clip_needs_the_filters_that_convert_it(self) -> None:
        for filters, missing in ((" .. tonemap V->V x\n", "zscale"), ("", "zscale and tonemap"), (self.filters, "")):
            with self.subTest(missing=missing):
                self.filters, self.answers = filters, [answer(PICTURE | HDR | {"duration": "10"})]
                found = "".join(self.problems(clip_film()))
                self.assertIn(f"this ffmpeg has no {missing} to convert them" if missing else "", found)
                self.assertEqual(bool(found), bool(missing))

    def test_check_without_ffmpeg_says_what_it_left_out(self) -> None:
        self.assertEqual(clip_notes(clip_film()), [])
        self.which.side_effect = lambda name: None if name == "ffprobe" else name
        self.assertEqual(self.problems(clip_film(from_s=99)), [])
        note = "ffprobe not found in PATH, so the length, sound and colors of the clips were not checked"
        self.assertEqual(clip_notes(clip_film()), [note])
        self.assertEqual(clip_notes(film_spec()), [])
        self.process.assert_not_called()
        self.assertEqual(clip_problems(film_spec(), self.root), [])

    def test_render_without_ffprobe_is_explained(self) -> None:
        self.which.return_value = None
        self.assertEqual(clips.read_parts(film_spec(), self.root), [])
        with self.assertRaisesRegex(RuntimeError, "ffprobe was not found in PATH, a film with clips needs it"):
            clips.read_parts(clip_film(), self.root)


if __name__ == "__main__":
    unittest.main()
