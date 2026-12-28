import io
import subprocess
import tempfile
import unittest
import unittest.mock as mock
from array import array
from fractions import Fraction
from pathlib import Path
from typing import IO

from reelskit import standards
from reelskit.delivery import cut_clip
from reelskit.delivery.cut_clip import CutClip, has_one_shape, plan
from reelskit.delivery.recording import Recording
from reelskit.film.clips import Source

NTSC = Fraction(30000, 1001)


def recording(
    size: tuple[int, int] = (1080, 1920), rate: Fraction = Fraction(30), channels: int = 2, transfer: str | None = None
) -> Recording:
    return Recording(Source(Path("talk.mp4"), size, 60.0, transfer=transfer), size, rate, channels)


def picture_filters(clip: CutClip) -> str:
    return cut_clip._picture_filters(clip.pieces[0], clip)


def sound_filters(start: float, speed: float = 1, channels: int = 2, seconds: float = 2) -> str:
    clip = plan([(recording(channels=channels), start, start + seconds * speed, speed)])
    return cut_clip._sound_filters(clip.pieces[0], clip.sample(clip.frames))


class PlanTests(unittest.TestCase):
    def test_every_part_gets_whole_frames(self) -> None:
        talk = recording()
        clip = plan([(talk, 0.5, 1.51, 1), (talk, 3, 5, 2), (talk, 0, 1, 0.5), (talk, 9, 9.001, 4)])
        self.assertEqual(
            [piece.frames for piece in clip.pieces], [range(30), range(30, 60), range(60, 120), range(120, 121)]
        )
        self.assertEqual((clip.frames, clip.seconds, clip.second(60)), (121, 121 / 30, 2))

    def test_sound_never_drifts_from_the_frames(self) -> None:
        clip = plan([(recording(rate=NTSC), 0, 0.3337, 1)] * 5000)
        self.assertEqual(clip.frames, 50000)
        for piece in (clip.pieces[0], clip.pieces[2499], clip.pieces[-1]):
            self.assertLess(abs(clip.sample(piece.frames.stop) / 48000 - clip.second(piece.frames.stop)), 1 / 48000)

    def test_clip_takes_the_highest_rate_and_the_largest_size(self) -> None:
        clip = plan([(recording((720, 1280), Fraction(25)), 0, 1, 1), (recording(rate=NTSC), 0, 1, 1)])
        self.assertEqual((clip.rate, clip.size, clip.frames), (NTSC, (1080, 1920), 60))
        self.assertTrue(has_one_shape(clip))
        self.assertEqual(plan([(recording((607, 1081)), 0, 1, 1)]).size, (608, 1080))

    def test_other_shapes_share_a_vertical_picture(self) -> None:
        clip = plan([(recording((3840, 2160)), 0, 1, 1), (recording((1080, 1350)), 0, 1, 1)])
        self.assertEqual(clip.size, (1080, 1920))
        self.assertEqual(
            plan([(recording((3840, 2160)), 0, 1, 1), (recording((1080, 1350)), 0, 1, 1)], layout=(1080, 1080)).size,
            (1080, 1080),
        )
        self.assertFalse(has_one_shape(clip))

    def test_every_second_part_is_enlarged_only_where_one_recording_jumps(self) -> None:
        talk, other = recording(), Recording(Source(Path("b.mp4"), (9, 16), 9), (9, 16), Fraction(30), 0)
        parts = [(talk, 0, 1), (talk, 2, 3), (talk, 3, 4), (talk, 5, 6), (talk, 1, 2), (other, 2, 3), (other, 0, 1)]
        clip = plan([(*part, 1.0) for part in parts], 1.1)
        self.assertEqual([piece.zoom for piece in clip.pieces], [1, 1.1, 1.1, 1, 1.1, 1, 1.1])
        self.assertEqual({piece.zoom for piece in plan([(*part, 1.0) for part in parts]).pieces}, {1})
        self.assertGreater(standards.CUT_ZOOM, 1)

    def test_turned_part_counts_with_its_new_shape(self) -> None:
        wide = recording((1920, 1080))
        clip = plan([(wide, 0, 1, 1)], turns=[(90, "")])
        self.assertEqual(clip.size, (1080, 1920))
        self.assertEqual(plan([(wide, 0, 1, 1)], turns=[(180, "")]).size, (1920, 1080))
        mixed = plan([(wide, 0, 1, 1), (recording(), 0, 1, 1)], turns=[(270, ""), (0, "")])
        self.assertTrue(has_one_shape(mixed))

    def test_clip_has_sound_when_one_recording_has_it(self) -> None:
        silent = recording(channels=0)
        self.assertFalse(plan([(silent, 0, 1, 1)]).has_sound)
        self.assertTrue(plan([(silent, 0, 1, 1), (recording(), 0, 1, 1)]).has_sound)


class FilterTests(unittest.TestCase):
    def test_picture_starts_at_the_moment_of_the_part(self) -> None:
        filters = picture_filters(plan([(recording(rate=NTSC), 5.5, 7.5, 2)]))
        self.assertIn("setpts=(PTS-1.000000/TB)/2+0.006673/TB,fps=30000/1001:start_time=0,", filters)
        self.assertIn(",trim=end_frame=30,", filters)
        self.assertIn("scale=w=max(1080", filters)
        self.assertIn("setpts=(PTS-0.500000/TB)/1+", picture_filters(plan([(recording(), 0.5, 2, 1)])))

    def test_turn_comes_before_flip_and_scaling(self) -> None:
        expected = {90: "transpose=clock", 180: "hflip,vflip", 270: "transpose=cclock"}
        for degrees, filters in expected.items():
            clip = plan([(recording(), 0, 1, 1)], turns=[(degrees, "horizontal")])
            self.assertIn(f",{filters},hflip,scale=", picture_filters(clip))
        self.assertIn(",vflip,scale=", picture_filters(plan([(recording(), 0, 1, 1)], turns=[(0, "vertical")])))

    def test_enlarged_part_is_cropped_to_the_size_of_the_clip(self) -> None:
        clip = plan([(recording(), 0, 1, 1), (recording(), 2, 3, 1)], 1.08)
        filters = cut_clip._picture_filters(clip.pieces[1], clip)
        self.assertIn("scale=w=max(1166\\,round(2074*dar)):h=max(2074\\,round(1166/dar)):", filters)
        self.assertIn(",crop=1080:1920,", filters)

    @mock.patch("reelskit.film.libplacebo.is_usable", return_value=False)
    def test_hdr_gets_the_colors_of_the_film(self, _usable: mock.Mock) -> None:
        self.assertIn("tonemap", picture_filters(plan([(recording(transfer="arib-std-b67"), 0, 1, 1)])))
        self.assertNotIn("tonemap", picture_filters(plan([(recording(), 0, 1, 1)])))

    def test_sound_is_cut_by_samples_and_faded_at_both_ends(self) -> None:
        filters = sound_filters(5.25)
        self.assertIn(
            "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,atrim=start_sample=48000,", filters
        )
        self.assertTrue(filters.endswith("atrim=end_sample=96000,afade=t=in:ns=480,afade=t=out:ss=95520:ns=480"))
        self.assertNotIn("atempo", filters)
        self.assertIn(
            "afade=t=in:ns=80,afade=t=out:ss=80:ns=80",
            cut_clip._sound_filters(plan([(recording(), 0, 1, 1)]).pieces[0], 160),
        )

    def test_volume_changes_one_part_before_its_fades(self) -> None:
        clip = plan([(recording(), 0, 1, 1), (recording(), 2, 3, 1)], volumes=[0, -4.5])
        first, second = (cut_clip._sound_filters(piece, 48000) for piece in clip.pieces)
        self.assertNotIn("volume", first)
        self.assertIn(",volume=-4.5dB,afade=t=in", second)

    def test_mono_sound_keeps_its_level(self) -> None:
        self.assertIn("pan=stereo|c0=c0|c1=c0,atrim", sound_filters(0, channels=1))

    def test_another_speed_waits_for_the_delay_of_the_filter(self) -> None:
        self.assertIn(
            "adelay=1024S:all=1,atrim=start_sample=0,asetpts=N/SR/TB,atempo=1.500000000,apad", sound_filters(0, 1.5)
        )
        self.assertIn("adelay=1536S:all=1,", sound_filters(0, 0.25))
        self.assertEqual(sound_filters(0, 4).count("atempo=2.000000000"), 2)


class CrossFadeTests(unittest.TestCase):
    def test_limits(self) -> None:
        self.assertEqual((standards.CUT_CROSS_FADE_S, standards.MAX_CUT_CROSS_FADE_S), (0.03, 0.5))

    def test_each_join_takes_half_of_the_fade_from_outside_each_part(self) -> None:
        talk = recording()
        clip = plan([(talk, 1, 2, 1), (talk, 4, 5, 1), (talk, 5, 6, 1)])
        (head, first), (second, third), (fourth, tail) = cut_clip._edges(clip)
        self.assertEqual((head, tail), (cut_clip.Edge(480), cut_clip.Edge(480)))
        self.assertEqual((first, second), (cut_clip.Edge(1440, 720, "qsin"),) * 2)
        self.assertEqual((third, fourth), (cut_clip.Edge(1440, 720),) * 2)
        filters = cut_clip._sound_filters(clip.pieces[1], 48000, second, third)
        self.assertIn(f"atrim=start_sample={48000 - 720},", filters)
        self.assertTrue(
            filters.endswith("atrim=end_sample=49440,afade=t=in:ns=1440:curve=qsin,afade=t=out:ss=48000:ns=1440")
        )

    def test_fade_fits_a_short_part_and_can_be_off(self) -> None:
        parts = [(recording(), 1, 2, 1), (recording(), 4, 4.1, 1)]
        self.assertEqual(cut_clip._edges(plan(parts, cross_fade=0.5))[1][0].fade, 4800)
        off = cut_clip._edges(plan(parts, cross_fade=0))
        self.assertEqual(off, [(cut_clip.Edge(480),) * 2] * 2)

    def test_silence_stands_for_sound_before_the_recording(self) -> None:
        clip = plan([(recording(), 0, 1, 1)])
        filters = cut_clip._sound_filters(clip.pieces[0], 48000, cut_clip.Edge(1440, 720))
        self.assertIn("adelay=720S:all=1,atrim=start_sample=0,", filters)

    def test_fades_of_two_parts_are_added(self) -> None:
        clip = plan([(recording(), 1, 2, 1), (recording(), 4, 5, 1)])

        def decode(piece: cut_clip.Piece, target: IO[bytes], *output: str) -> None:
            total = int(output[3].split("atrim=end_sample=")[1].split(",")[0])
            target.write(array("f", [piece.start] * 2 * total).tobytes())

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(cut_clip, "_decode", decode):
            cut_clip._save_sound(clip, out := Path(folder, "sound.raw"))
            sound = array("f", out.read_bytes())
        self.assertEqual(len(sound), 2 * 96000)
        self.assertEqual([sound[2 * at] for at in (47279, 47280, 48719, 48720)], [1, 5, 5, 4])


class EncoderTests(unittest.TestCase):
    """The recordings are read by one program and the clip is written by another. The one that failed must be named."""

    def run_with(self, encoder: mock.Mock, works: bool) -> None:
        encoder.stdin = io.BytesIO()
        with (
            mock.patch.object(subprocess, "Popen", return_value=encoder),
            cut_clip._encoding(["ffmpeg"], 3) as pixels,
        ):
            pixels.write(b"frame")
            if not works:
                raise RuntimeError("the cut of talk.mp4 at 1 s failed: broken")

    def test_broken_recording_stops_the_encoder(self) -> None:
        encoder = mock.Mock(returncode=None, **{"poll.return_value": None})
        encoder.wait.side_effect = [subprocess.TimeoutExpired("ffmpeg", 1), 1]
        with self.assertRaisesRegex(RuntimeError, "the cut of talk.mp4 at 1 s failed"):
            self.run_with(encoder, works=False)
        encoder.kill.assert_called_once_with()

    def test_failed_encoder_explains_the_broken_pipe(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "^ffmpeg failed: "):
            self.run_with(mock.Mock(returncode=1, **{"poll.return_value": 1}), works=False)

    def test_finished_encoder_gets_the_end_of_the_pictures(self) -> None:
        encoder = mock.Mock(returncode=0, **{"poll.return_value": 0})
        self.run_with(encoder, works=True)
        self.assertTrue(encoder.stdin.closed)
        encoder.kill.assert_not_called()


if __name__ == "__main__":
    unittest.main()
