import shutil
import subprocess
import time
import unittest

from live_support import LiveTestCase, probe, raw_picture
from support import ROOT

SCORE = """
from reelskit.sound import mix, synth


def compose():
    track = mix.Bus(2.0)
    for beat in range(4):
        track.add(synth.kick(), beat * 0.5)
        track.add(synth.pluck(60 + beat), beat * 0.5 + 0.25)
    return mix.master(track.data)
"""


class TextFilmTests(LiveTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.reels("init", "text")
        self.project = self.root / "work/projects/text"
        self.film = {
            "duration_s": 4,
            "fps": 30,
            "size": [1080, 1920],
            "background": "#101018",
            "font": self.font(),
            "scenes": [
                {"start": 0, "end": 2, "text": "Zażółć gęślą\njaźń", "size": 90, "y": 800, "fade_s": 0.2},
                {"start": 2, "end": 4, "text": "Second", "size": 90, "y": 1200, "fade_s": 0.2},
            ],
        }

    def test_text_film_has_picture_sound_and_the_right_loudness(self) -> None:
        self.write("work/projects/text/data/film.json", self.film)
        self.reels("check", self.project)
        output = self.reels("render", self.project, "--quality", "draft", "--size", "720p")
        out = self.project / "out/text.mp4"
        self.assertIn("[OK] loudness", output)
        streams = probe(out)
        video, audio = streams["video"], streams["audio"]
        self.assertEqual((video["width"], video["height"], video["nb_frames"]), (720, 1280, "120"))
        self.assertEqual((video["codec_name"], audio["codec_name"], audio["sample_rate"]), ("h264", "aac", "48000"))
        for moment, top in ((1, 800), (3, 1200)):
            pixels = raw_picture(out, moment, (180, 40), f"iw:ih*200/1920:0:ih*{top}/1920")
            self.assertGreater(max(pixels) - min(pixels), 150, f"no text at {moment} s")
        empty = raw_picture(out, 1, (180, 40), "iw:ih*200/1920:0:ih*1200/1920")
        self.assertLess(max(empty) - min(empty), 10, "the second scene shows too early")
        self.assertIn("render_finished", self.reels("events"))

    def test_missing_font_gives_a_readable_error(self) -> None:
        self.write("work/projects/text/data/film.json", self.film | {"font": "work/assets/fonts/None.ttf"})
        self.assertIn("missing font file", self.reels("render", self.project, code=2))


class MotionFilmTests(LiveTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.reels("init", "motion")
        self.project = self.root / "work/projects/motion"
        shutil.copytree(ROOT / "templates/project/film", self.project / "film", dirs_exist_ok=True)
        self.page = "work/projects/motion/film/index.html"

    def test_animated_film_moves_and_plays_its_score(self) -> None:
        score = "work/projects/motion/film/score.py"
        self.write(score, SCORE)
        self.write("work/projects/motion/data/motion.json", {"page": self.page, "duration": 2, "score": score})
        output = self.reels("render", self.project, "--quality", "draft", "--size", "720p", "--workers", "2")
        self.assertIn("[OK] loudness", output)
        out = self.project / "out/motion.mp4"
        streams = probe(out)
        self.assertEqual((streams["video"]["width"], streams["video"]["nb_frames"]), (720, "60"))
        self.assertEqual(streams["audio"]["channels"], 2)
        first, last = (raw_picture(out, moment, (90, 160)) for moment in (0, 1.5))
        self.assertGreater(sum(abs(a - b) for a, b in zip(first, last, strict=True)) / len(first), 2)

    def test_review_sheet_has_every_requested_frame(self) -> None:
        self.write("work/projects/motion/data/motion.json", {"page": self.page, "duration": 2})
        self.reels("frames", self.project, "--at", "0.5", "1", "1.5")
        sheet = probe(self.project / "out/frames.png")["video"]
        self.assertEqual((sheet["codec_name"], sheet["width"]), ("png", 6 * 360 + 5 * 8))

    def test_broken_page_reports_its_own_error(self) -> None:
        self.write("work/projects/motion/film/film.js", "throw new Error('broken scene');")
        self.write("work/projects/motion/data/motion.json", {"page": self.page, "duration": 2})
        started = time.monotonic()
        self.assertIn("broken scene", self.reels("frames", self.project, code=2))
        self.assertLess(time.monotonic() - started, 20, "the error waits for the start timeout")


class FootageTests(LiveTestCase):
    def test_repeated_frames_lower_the_recommended_fps(self) -> None:
        self.reels("init", "clip", "--content", "gaming")
        project = self.root / "work/projects/clip"
        target = project / "video/doubled.mp4"
        target.parent.mkdir(exist_ok=True)
        command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=4"]
        command += ["-r", "60", "-c:v", "libx264", "-preset", "ultrafast", str(target)]
        subprocess.run(command, check=True)
        output = self.reels("recommend", project)
        self.assertIn("doubled.mp4", output)
        self.assertIn("30 fps", output)


if __name__ == "__main__":
    unittest.main()
