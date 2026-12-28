import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from reelskit.cli.app import main
from reelskit.delivery import otio


class TimelineTest(unittest.TestCase):
    def test_scenes_sounds_and_notes_have_tracks_of_their_own(self) -> None:
        text = otio.timeline(
            "bread",
            30,
            [otio.Media("scene-01.mp4", 45), otio.Media("scene-02.mp4", 15)],
            [("Voice", otio.Media("voice.wav", 60))],
            [("Captions", [otio.Note("Fresh", 3, 30)]), ("Markers", [])],
        )
        tracks = json.loads(text)["tracks"]["children"]
        self.assertEqual([track["name"] for track in tracks], ["Scenes", "Captions", "Voice"])
        self.assertEqual([clip["source_range"]["duration"]["value"] for clip in tracks[0]["children"]], [45, 15])
        self.assertEqual(tracks[1]["children"][0]["markers"][0]["marked_range"]["start_time"]["value"], 3)
        self.assertEqual(tracks[2]["children"][0]["media_reference"]["target_url"], "voice.wav")


class ProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = self.root / "work" / "projects" / "bread"
        data = self.project / "data"
        data.mkdir(parents=True)
        film = {
            "duration_s": 2,
            "size": [1080, 1920],
            "background": "#000000",
            "font": "font.ttf",
            "scenes": [{"start": 0, "end": 1, "text": "Bread"}, {"start": 1, "end": 2, "text": "Today"}],
        }
        (data / "film.json").write_text(json.dumps(film), encoding="utf-8")
        captions = {"captions": [{"start": 0, "end": 1, "text": "Bread"}]}
        (data / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
        (data / "beats.json").write_text(json.dumps({"beats": [0, 0.5, 1], "bars": [0, 1]}), encoding="utf-8")
        (data / "reel.json").write_text("{}", encoding="utf-8")
        (self.root / "font.ttf").write_bytes(b"font")
        self.enterContext(contextlib.chdir(self.root))

    def export(self, *options: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["export", "work/projects/bread", "--timeline", "otio", *options])
        return code, output.getvalue()

    def test_options_of_a_render_are_refused(self) -> None:
        code, output = self.export("--platform", "tiktok")
        self.assertNotEqual(code, 0)
        self.assertIn("remove --platform", output)

    def test_a_film_must_be_rendered_first(self) -> None:
        code, output = self.export()
        self.assertNotEqual(code, 0)
        self.assertIn("reels render", output)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is needed")
    def test_all_files_are_in_one_folder(self) -> None:
        out = self.project / "out"
        out.mkdir()
        picture = ("-f", "lavfi", "-i", "color=s=108x192:r=10:d=2")
        sound = ("-f", "lavfi", "-i", "sine=d=2")
        for arguments in ((*picture, *sound, "-pix_fmt", "yuv420p", "bread.mp4"), (*sound, "bread.voice.wav")):
            subprocess.run(["ffmpeg", "-v", "error", *arguments], cwd=out, check=True)
        code, output = self.export()
        self.assertEqual(code, 0, output)
        folder = out / "timeline"
        tracks = json.loads((folder / "bread.otio").read_text(encoding="utf-8"))["tracks"]["children"]
        self.assertEqual([track["name"] for track in tracks], ["Scenes", "Captions", "Markers", "Voice"])
        names = [
            clip["media_reference"]["target_url"] for track in (tracks[0], tracks[3]) for clip in track["children"]
        ]
        self.assertEqual(names, ["scene-01.mp4", "scene-02.mp4", "voice.wav"])
        for name in (*names, "captions.srt"):
            self.assertTrue((folder / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
