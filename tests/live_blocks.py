import json
import statistics
import subprocess
import unittest
from pathlib import Path

from live_support import LiveTestCase, picture_distance, probe, shown_colors
from reelskit.project import blocks
from support import load_script

block_previews = load_script("block_previews")
MISTAKES = {
    "{}": 'the block quote needs the setting "text"',
    "{ text: 'A', autor: 'B' }": 'the block quote has no setting "autor", it has: from, to, tone, text, author, role',
    "{ text: 'A', tone: 'red' }": 'the block quote has the tones light, dark, accent, not "red"',
    "{ text: 'A', from: 3, to: 2 }": "the block quote must end after its start, not from 3 to 2",
    "{ text: 'Word '.repeat(400) }": "the texts of the block quote are too long for the safe area",
}
CALL = """import('/blocks/quote.js').then(({ quote }) => {
  const scene = quote(document.getElementById('stage'), SETTINGS);
  document.body.append(scene.root);
  scene.update(1);
  return '';
}).catch((error) => error.message)"""


def small_picture(png: bytes) -> bytes:
    """Return a picture so small that the font of the system hardly changes it."""
    command = ["ffmpeg", "-v", "error", "-i", "-", "-vf", "scale=18:32:flags=area,format=rgb24", "-f", "rawvideo", "-"]
    return subprocess.run(command, input=png, capture_output=True, check=True).stdout


def difference(first: bytes, second: bytes) -> float:
    return statistics.fmean(abs(a - b) for a, b in zip(first, second, strict=True))


class ReadySceneTests(LiveTestCase):
    def film_of(self, *names: str) -> Path:
        """Put the blocks into a new project as ``reels blocks add`` says."""
        self.reels("init", "reel")
        project = self.root / "work/projects/reel"
        added = json.loads(self.reels("blocks", "add", *names, project, "--json"))["data"]
        script = project / "film/film.js"
        changes = {
            "const DURATION = 4;": f"const DURATION = {added['duration_s']};",
            "[opening()]": "\n".join(("[opening(),", *(block["scene"] for block in added["blocks"]), "]")),
        }
        lines = [*(block["import"] for block in added["blocks"]), script.read_text(encoding="utf-8")]
        code = "\n".join(lines)
        for old, new in changes.items():
            self.assertIn(old, code)
            code = code.replace(old, new)
        script.write_text(code, encoding="utf-8")
        for name, field in (("motion", "duration"), ("reel", "duration_s")):
            file = project / f"data/{name}.json"
            settings = json.loads(file.read_text(encoding="utf-8")) | {field: added["duration_s"]}
            file.write_text(json.dumps(settings), encoding="utf-8")
        return project

    def test_every_block_works_in_a_new_project(self) -> None:
        theme = {"color": {"$type": "color", "accent": {"$value": "#8a1fc4"}, "paper": {"$value": "#fff4e0"}}}
        self.write("work/assets/brand/theme.json", theme)
        project = self.film_of(*(block.name for block in blocks.catalogue()))
        checked = self.reels("check", project, "--deep")
        self.assertIn("[OK] no text stays outside the safe area", checked)
        self.assertNotIn("[WARN] film/blocks/", checked)
        cover = self.root / "cover.png"
        self.reels("cover", project, "--at", "12", "--out", cover)
        self.assertEqual(shown_colors(cover, 0, [(540, 1800)]), [(0x8A, 0x1F, 0xC4)])
        part_with_a_cut = ("--from", "8.5", "--to", "9.5", "--quality", "draft", "--size", "720p", "--workers", "2")
        self.assertNotIn("different film lengths", self.reels("render", project, *part_with_a_cut))
        part = project / "out/reel.preview.mp4"
        self.assertEqual(probe(part)["video"]["nb_frames"], "30")
        self.assertGreater(picture_distance((part, 0), (part, 0.9)), 3)

    def test_previews_show_the_blocks(self) -> None:
        drawn = {name: small_picture(png) for name, png in block_previews.draw(blocks.catalogue()).items()}
        saved = {block.name: small_picture(block.preview.read_bytes()) for block in blocks.catalogue()}
        for name, picture in drawn.items():
            with self.subTest(name):
                nearest = min(saved, key=lambda other: difference(picture, saved[other]))
                self.assertEqual(nearest, name, "run python scripts/block_previews.py")
                self.assertLess(difference(picture, saved[name]), 12, "run python scripts/block_previews.py")

    def test_wrong_settings_are_explained(self) -> None:
        with block_previews.film_page(blocks.choose(["quote"])) as camera:
            for settings, message in MISTAKES.items():
                with self.subTest(settings):
                    self.assertEqual(camera.ask(0, CALL.replace("SETTINGS", settings)), message)


if __name__ == "__main__":
    unittest.main()
