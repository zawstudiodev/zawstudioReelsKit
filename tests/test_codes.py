import contextlib
import io
import json
import math
import re
import shutil
import tempfile
import unittest
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from reelskit.agents.sync import RECORD_NAME, TARGETS
from reelskit.cli.app import main
from reelskit.cli.codes import CATALOGUE, GENERAL, identify
from reelskit.delivery.footage import Clip, Footage
from reelskit.delivery.profiles import PLATFORMS
from reelskit.film import soundtrack
from reelskit.film.providers import require_provider
from reelskit.film.spec import Audio
from reelskit.motion.score import run_score
from reelskit.project import workspace
from support import ROOT, scene, tiny_font, touch

ROW = re.compile(r"^\| `([a-z_.]+)` \| (.+) \|$", re.MULTILINE)
PROJECT = Path("reel")
FILM: dict[str, Any] = {
    "duration_s": 4,
    "fps": 30,
    "size": [1080, 1920],
    "background": "#000000",
    "font": "main.ttf",
    "scenes": [scene(size=90, y=900)],
}
MOTION = {"page": "page.html", "duration": 4}
SENTENCES = (
    "Next steps: follow us",
    "Find the missing file in time",
    "Your goal must be a number",
    "a; b must be text",
)
QUOTED = (
    ("command.crashed", "unexpected error: ValueError: {}"),
    ("argument.unknown", "unrecognized arguments: {}"),
    ("argument.invalid", "argument --size: {}"),
    ("argument.invalid", "argument --size: invalid choice: '{}' (choose from 720p, 1080p, 4k)"),
    ("program.failed", "ffmpeg failed: {}"),
    ("program.failed", "[image2 @ 0x55d0c8a0] {}"),
    ("program.failed", "Stream map failed.\n[out#0/mp4 @ 0000021bfe9d7140] {}"),
    ("page.not_started", "the film page did not start: {}"),
    ("page.failed", "the film page failed at 1.5 s: {}"),
    ("page.not_captured", "the browser cannot capture 1.5 s of the film: {}"),
    ("file.system_error", "[Errno 13] Permission denied: {}"),
    ("score.failed", "film/score.py, line 3: ValueError: {}"),
    ("score.type", "motion.json: score must be a Python file with a compose() function, not {}"),
    ("name.unknown", "reel.json: unknown platform '{}'. Available: all, instagram, tiktok, youtube"),
    ("json.unknown_field", "reel.json: unknown fields: {}"),
    ("film.color", "film.json: scenes item 1: invalid color: {}"),
    ("composition.provider", "film.json: composition needs the provider 'hyperframes', not '{}'"),
    ("scene.time", "film.json: scenes item 1: scene '{}': start must be lower than end"),
    ("captions.no_time", "caption 2, after 0:01.000: text without a time: '{}'"),
    ("assets.path", "asset path is not allowed: {}"),
    ("assets.path", "song: asset path is not allowed: {}"),
    ("assets.kind", "song: unknown kind '{}'"),
    ("chromium.broken", "Chromium is installed but does not start. Run: playwright install chromium\n{}"),
)
NAMED = (
    ("file.missing", "{}: missing file music/song.wav"),
    ("margin.left", "{}: left edge at 100 px, minimum is 130 px"),
    ("margin.right", "{}: right edge at 980.5 px, maximum is 950 px"),
    ("margin.top", "{}: top edge at -5 px, the apps cover everything above 288 px"),
    ("margin.bottom", "{}: bottom edge at 1800 px, tiktok covers everything below 1248 px"),
    ("element.size", "{}: y and height must be set together"),
    ("font.not_checked", "{} is damaged, so its characters were not checked"),
    ("footage.few_frames", "{}: saved as 60 fps, but shows about 30 new frames/s"),
    ("footage.soft_crop", "{}: a full-screen vertical crop is enlarged 1.8 times and looks soft"),
    ("captions.encoding", "{} was read as Windows-1250. Check the special characters."),
    ("assets.path", "{}: asset path is not allowed: ../song.wav"),
    ("assets.duplicate", "{}: duplicate id"),
    ("assets.kind", "{}: unknown kind 'melody'"),
    ("assets.license", "{}: missing license (required for music)"),
    ("assets.changed", "{}: SHA-256 does not match the manifest (was the file changed?)"),
    ("skills.header", "{}: the header is not closed with ---"),
    ("skills.name", "{}: name must match the folder"),
    ("skills.no_description", "{}: missing description"),
    ("skills.own_folder", "{} was not created by a sync, rename or remove it first"),
)
REEL = {"slug": "reel", "format": "9:16", "fps": "auto", "resolution": "auto", "duration_s": 4, "elements": []}


def examples() -> list[tuple[str, str]]:
    """Return the codes of the docs with their messages."""
    text = (ROOT / "docs/architecture/08-ui-ux.md").read_text(encoding="utf-8")
    rows = ROW.findall(text.partition("### Message codes")[2])
    return [(code, example.strip("` ").replace(r"\n", "\n")) for code, example in rows]


class CatalogueTests(unittest.TestCase):
    def test_docs_list_every_code_with_a_message_that_gets_it(self) -> None:
        rows = examples()
        self.assertEqual([code for code, _ in rows], [*(code for code, _ in CATALOGUE), GENERAL])
        for code, example in rows:
            with self.subTest(code):
                self.assertEqual(identify(example)[0], code)

    def test_codes_are_unique_and_name_their_area(self) -> None:
        codes = [code for code, _ in CATALOGUE]
        self.assertEqual(len(codes), len(set(codes)))
        for code in codes:
            self.assertRegex(code, r"^[a-z]+\.[a-z]+(_[a-z]+)*$")

    def test_message_names_the_file_that_the_command_wrote(self) -> None:
        for text, file in (
            ("rendered: work/projects/żółw/out/żółw.mp4", "work/projects/żółw/out/żółw.mp4"),
            (r"saved the cover, 1080p (1080 x 1920): C:\films\my cover.png", r"C:\films\my cover.png"),
            ("saved a sheet of 3 frames: out/frames.png", "out/frames.png"),
            ("2 captions imported to data/captions.json", "data/captions.json"),
            ("cannot replace out/film.mp4: close the program that has it open", None),
        ):
            with self.subTest(text):
                self.assertEqual(identify(text)[1], file)

    def test_choices_of_a_pattern_are_in_a_group(self) -> None:
        """The order of the patterns depends on their first and last character, so a loose ``|`` would mislead it."""
        for code, pattern in CATALOGUE:
            rest = re.sub(r"\\.|\[[^]]+\]", "", pattern)
            while (shorter := re.sub(r"\([^()]*\)", "", rest)) != rest:
                rest = shorter
            with self.subTest(code):
                self.assertNotRegex(rest, "[(|)]")


class UserTextTests(unittest.TestCase):
    """A text of the user or of another program must never choose the code of the message that holds it."""

    def assert_code(self, code: str, template: str, texts: Collection[str]) -> None:
        for text in texts:
            with self.subTest(code, text=text):
                self.assertEqual(identify(template.format(text))[0], code)

    def test_quoted_text_that_looks_like_another_message(self) -> None:
        texts = [*SENTENCES, *(example for _, example in examples())]
        texts += [f"a; {text}" for text in texts]
        for code, template in QUOTED:
            self.assert_code(code, template, texts)

    def test_names_that_look_like_the_start_of_another_message(self) -> None:
        """A name such as ``ffmpeg failed`` is left out: a message with any text after it cannot be told apart."""
        starts = [example.partition(": ")[0] for _, example in examples() if ": " in example]
        names = {"build failed", "score.py", *starts} - {template.partition(": {}")[0] for _, template in QUOTED}
        for code, template in NAMED:
            self.assert_code(code, template, names)


class RealMessagesTests(unittest.TestCase):
    """Runs the real commands and functions with broken input, so a changed message cannot lose its code."""

    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        touch(Path("page.html"))
        touch(Path("main.ttf"), tiny_font("AB "))
        self.write(reel=REEL)

    def write(self, **files: object) -> None:
        """Write the JSON files of the project. Text is written as it is, None removes a file."""
        for name, content in files.items():
            path = PROJECT / "data" / f"{name}.json"
            if content is None:
                path.unlink(missing_ok=True)
            else:
                touch(path, (content if isinstance(content, str) else json.dumps(content)).encode())

    def codes(self, *arguments: str | Path) -> list[str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            main([*map(str, arguments), "--json"])
        return [message["code"] for message in json.loads(output.getvalue())["messages"]]

    def assert_check(self, cases: Sequence[tuple[dict[str, object], Sequence[str]]]) -> None:
        for files, codes in cases:
            with self.subTest(codes=codes):
                self.write(**{"reel": REEL, "film": None, "motion": None, "captions": None} | files)
                self.assertEqual(self.codes("check", PROJECT), list(codes))

    def test_project_configuration(self) -> None:
        self.assert_check(
            (
                ({"film": FILM}, ["project.valid"]),
                ({}, ["film.missing", "project.valid"]),
                ({"reel": None}, ["file.missing"]),
                ({"reel": "{"}, ["json.syntax"]),
                ({"reel": "[]"}, ["json.not_object"]),
                ({"reel": "{}"}, ["json.missing_field"]),
                ({"reel": REEL | {"format": "16:9", "fps": 29}}, ["setting.format", "setting.fps"]),
                ({"reel": REEL | {"platform": "vimeo", "quality": "best"}}, ["name.unknown", "name.unknown"]),
                ({"reel": REEL | {"resolution": "9k", "content": "x"}}, ["name.unknown", "name.unknown"]),
                ({"reel": REEL | {"duration_s": 500}}, ["setting.duration"]),
                ({"reel": REEL | {"slug": 1, "qualty": "draft"}}, ["json.unknown_field", "json.wrong_type"]),
                ({"reel": REEL | {"fsp": 1, "one": 2}}, ["json.unknown_field", "json.unknown_field"]),
            )
        )
        touch(PROJECT / "data" / "reel.json", '{"slug": "żółw"}'.encode("cp1250"))
        self.assertEqual(self.codes("check", PROJECT), ["json.encoding"])

    def test_margins(self) -> None:
        wide = {"name": "wide", "x": 100, "width": 900}
        high = {"name": "high", "x": 200, "width": 100, "y": 100, "height": 1700}
        for platform in PLATFORMS:
            reel = REEL | {"platform": platform, "elements": [wide, high]}
            codes = ["margin.left", "margin.right", "margin.top", "margin.bottom"]
            self.assert_check([({"reel": reel}, codes)])
        half, negative = high | {"height": None}, wide | {"width": -5}
        self.assert_check([({"reel": REEL | {"elements": [half, negative]}}, ["element.size", "element.size"])])

    def test_texts_of_the_user_do_not_choose_the_code(self) -> None:
        for text in SENTENCES:
            with self.subTest(text):
                touch(Path("film.srt"), f"1\n00:00:00,000 --> 00:00:01,000\nA\n\n{text}\n".encode())
                self.assertEqual(self.codes("captions", PROJECT, "film.srt"), ["captions.no_time"])
                reversed_scene = FILM | {"scenes": [scene(size=90, y=900, start=2, text=text)]}
                self.assert_check([({"film": reversed_scene}, ["scene.time"])])
        names = ("usage", "removed", "build failed", "tests", "python", "missing file")
        elements = [{"name": name, "x": 200, "width": 800} for name in names]
        self.assert_check([({"reel": REEL | {"elements": elements}}, ["margin.right"] * len(names))])
        touch(workspace.ASSETS / "music" / "one.wav", b"1")
        self.assertIn("assets.scanned", self.codes("assets", "scan"))
        manifest = workspace.ASSETS / "manifest.json"
        entry = json.loads(manifest.read_text(encoding="utf-8"))["assets"][0]
        manifest.write_text(json.dumps({"assets": [entry | {"id": name} for name in names]}), encoding="utf-8")
        self.assertEqual(self.codes("assets", "verify"), ["assets.license"] * len(names))

    def test_every_problem_of_a_render_is_a_message(self) -> None:
        self.write(motion=MOTION | {"page": "none; score.py.html", "width": 720, "audio_lufs": 0})
        self.assertEqual(self.codes("render", PROJECT), ["setting.layout_size", "setting.loudness", "file.missing"])

    def test_animated_film(self) -> None:
        touch(Path("song.wav"))
        self.assert_check(
            (
                ({"motion": MOTION, "film": FILM}, ["film.two_files", "project.valid"]),
                ({"motion": MOTION | {"duration": 6}}, ["film.length_differs", "project.valid"]),
                ({"motion": MOTION | {"page": "none.html"}}, ["file.missing"]),
                ({"motion": MOTION | {"score": "song.wav"}}, ["score.type"]),
                ({"motion": MOTION | {"width": 720}}, ["setting.layout_size"]),
                ({"motion": MOTION | {"fps": 29, "duration": 1}}, ["setting.fps", "setting.duration"]),
                ({"motion": MOTION | {"fps": 0, "duration": 0}}, ["setting.duration", "setting.fps"]),
                ({"motion": MOTION | {"samples": 0, "shutter": 2}}, ["setting.motion_blur"] * 2),
                ({"motion": MOTION | {"audio_lufs": 0}}, ["setting.loudness"]),
            )
        )

    def test_text_film(self) -> None:
        touch(Path("song.wav"))
        touch(Path("logo.png"))
        box = {"x": 0, "y": 0, "w": 2000, "h": 10, "color": "#ffffff"}
        logo = {"x": 900, "y": 300, "w": 400}
        self.assert_check(
            (
                ({"film": FILM | {"fps": 29}}, ["setting.fps"]),
                ({"film": FILM | {"size": [720, 1280]}}, ["setting.layout_size"]),
                ({"film": FILM | {"size": [720]}}, ["json.wrong_type"]),
                ({"film": FILM | {"audio_lufs": 0}}, ["setting.loudness"]),
                ({"film": FILM | {"duration_s": 1}}, ["setting.duration", "scene.after_film"]),
                ({"film": FILM | {"scenes": []}}, ["film.no_scenes"]),
                ({"film": FILM | {"background": "red"}}, ["film.color"]),
                ({"film": FILM | {"font": "none.ttf"}}, ["font.missing"]),
                ({"film": FILM | {"logo": "none.png"}}, ["logo.missing"]),
                ({"film": FILM | {"audio": {"file": "none.wav"}}}, ["audio.missing"]),
                ({"film": FILM | {"audio": {"file": "song.wav"}}}, ["audio.license", "project.valid"]),
                ({"film": FILM | {"audio": {"file": "song.wav", "volume": 2}}}, ["audio.volume"]),
                ({"film": FILM | {"audio": {"file": "song.wav", "start_s": -1}}}, ["audio.time"]),
                ({"film": FILM | {"audio": {"file": "song.wav", "fade_in_s": 9}}}, ["audio.fades"]),
                ({"film": FILM | {"provider": "none"}}, ["name.unknown"]),
                ({"film": FILM | {"provider": "hyperframes"}}, ["composition.missing"]),
                ({"film": FILM | {"composition": "page.html"}}, ["composition.unused_fields"]),
                ({"film": {"duration_s": 4, "composition": "none.html"}}, ["composition.missing"]),
                (
                    {"film": {"duration_s": 4, "composition": "page.html", "provider": "ffmpeg"}},
                    ["composition.provider"],
                ),
            )
        )
        for changes, code in (
            ({"start": 2}, "scene.time"),
            ({"text": " "}, "scene.empty"),
            ({"color": "red"}, "film.color"),
            ({"size": 9}, "scene.text_size"),
            ({"size": 1400, "text": "A\nB"}, "scene.text_height"),
            ({"y": 1900}, "scene.text_position"),
            ({"fade_s": 5}, "scene.fade"),
            ({"boxes": [box]}, "scene.box"),
            ({"boxes": [box | {"w": 0}]}, "scene.box"),
            ({"text": "Ż"}, "font.characters"),
            ({"logo": logo}, "logo.outside"),
            ({"logo": logo | {"w": 0}}, "logo.size"),
        ):
            film = FILM | {"logo": "logo.png", "scenes": [scene(size=90, y=900) | changes]}
            self.assert_check([({"film": film}, [code])])
        overlap = FILM | {"scenes": [scene(size=90, y=900), scene(size=90, y=910)]}
        self.assert_check([({"film": overlap}, ["scene.overlap", "project.valid"])])
        self.write(film=FILM | {"scenes": [scene(logo=logo)]})
        self.assertEqual(self.codes("render", PROJECT), ["logo.missing", "logo.outside"])
        touch(Path("main.ttf"), b"not a font")
        self.assert_check([({"film": FILM}, ["font.not_checked", "project.valid"])])

    def test_captions(self) -> None:
        self.assertEqual(self.codes("captions", "none"), ["project.missing"])
        self.assertEqual(self.codes("captions", PROJECT), ["captions.not_imported"])
        good = "1\n00:00:00,000 --> 00:00:02,000\nA B\n"
        for text, codes in (
            ("", ["captions.no_captions"]),
            ("1\n00:00 -> 00:02\nA\n", ["captions.no_time"]),
            (f"{good}2\n00:00:02,000 --> 00:00:03,000\nB\n", ["captions.no_empty_line"]),
            (f"{good}\n2\n00:00:02,000 --> 00:00:03,000\n", ["captions.no_text"]),
            (f"{good}\n2\n00:00:01,000 --> 00:00:03,000\nB\n", ["captions.overlap"]),
            (f"{good}\n2\n00:00:03,000 --> 00:00:09,000\nB\n", ["captions.after_film"]),
            ("1\n00:00:02,000 --> 00:00:01,000\nA\n", ["captions.reversed"]),
            (good.replace("A B", "A" * 90), ["captions.too_fast", "captions.imported"]),
            (good, ["captions.other_saved"]),
        ):
            with self.subTest(codes=codes):
                touch(Path("film.srt"), text.encode())
                self.assertEqual(self.codes("captions", PROJECT, "film.srt"), codes)
        touch(Path("film.srt"), good.replace("A B", "ż").encode("cp1250"))
        codes = ["captions.encoding", "captions.imported"]
        self.assertEqual(self.codes("captions", PROJECT, "film.srt", "--replace"), codes)
        self.assertEqual(self.codes("captions", PROJECT), ["captions.valid"])
        early = {"captions": [{"start": -1, "end": 1, "text": "A"}]}
        self.assert_check([({"film": FILM, "captions": early}, ["captions.before_film"])])

    def test_assets(self) -> None:
        root = workspace.ASSETS
        touch(root / "music" / "one.wav", b"1")
        touch(root / "one.wav", b"2")
        codes = ["assets.wrong_folder", "assets.no_entry", "assets.scanned"]
        self.assertEqual(self.codes("assets", "scan"), codes)
        manifest = root / "manifest.json"
        entry = json.loads(manifest.read_text(encoding="utf-8"))["assets"][0]
        self.assertEqual(self.codes("assets", "verify"), ["assets.license"])
        (root / "music" / "one.wav").rename(root / "music" / "two.wav")
        self.assertIn("assets.moved", self.codes("assets", "scan"))
        (root / "music" / "two.wav").unlink()
        self.assertIn("file.removed", self.codes("assets", "scan"))
        licensed = entry | {"license": "CC0"}
        for content, code in (
            ([licensed], "file.missing"),
            ([licensed | {"path": "../one.wav"}], "assets.path"),
            ([licensed, licensed], "assets.duplicate"),
            ([licensed | {"kind": "melody"}], "assets.kind"),
            ([{}], "json.missing_field"),
            ([5], "json.wrong_type"),
            (5, "json.wrong_type"),
            ([licensed | {"tags": 1}], "json.wrong_type"),
        ):
            with self.subTest(code=code):
                manifest.write_text(json.dumps({"assets": content}), encoding="utf-8")
                self.assertIn(code, self.codes("assets", "verify"))
        manifest.write_text(json.dumps({"assets": [licensed]}), encoding="utf-8")
        self.assertIn("assets.not_found", self.codes("assets", "scan"))
        touch(root / "music" / "one.wav", b"changed")
        self.assertEqual(self.codes("assets", "verify"), ["assets.changed"])
        touch(root / "music" / "one.wav", b"1")
        self.assertEqual(self.codes("assets", "verify"), ["assets.valid"])

    def test_skills(self) -> None:
        self.assertEqual(self.codes("skills", "list"), ["skills.no_repository"])
        touch(Path("src/reelskit/cli.py"))
        for text, code in (
            ("name: demo", "skills.header"),
            ("---\nname: demo", "skills.header"),
            ("---\nname: other\ndescription: A\n---", "skills.name"),
            ("---\nname: demo\n---", "skills.no_description"),
            ("---\nname: demo\ndescription: A\n---", "skills.valid"),
        ):
            with self.subTest(text):
                touch(Path(".agents/skills/demo/SKILL.md"), text.encode())
                self.assertEqual(self.codes("skills", "list"), [code])
        self.assertEqual(self.codes("skills", "sync", "--agent", "none"), ["argument.invalid"])
        touch(Path(".agents/skills/other/SKILL.md"), b"---\nname: demo\n---")
        self.assertEqual(self.codes("skills", "sync"), ["skills.name", "skills.no_description"])
        shutil.rmtree(".agents/skills/other")
        for agent, folder in TARGETS.items():
            code = "skills.not_needed" if folder is None else "skills.copied"
            self.assertEqual(self.codes("skills", "sync", "--agent", agent), [code])
        folder = next(folder for folder in TARGETS.values() if folder is not None)
        touch(folder / RECORD_NAME)
        self.assertEqual(self.codes("skills", "sync"), ["skills.damaged_record"])
        (folder / RECORD_NAME).unlink()
        touch(folder / "demo" / "SKILL.md", b"own")
        self.assertEqual(self.codes("skills", "sync"), ["skills.own_folder"])

    def test_moments_files_and_options(self) -> None:
        self.write(motion=MOTION)
        touch(Path("folder.mp4/file"))
        out = PROJECT / "out" / "reel.mp4"
        for arguments, code in (
            (["render", "none"], "film.missing"),
            (["render", PROJECT, "--out", "film.mov"], "output.file_type"),
            (["render", PROJECT, "--out", "folder.mp4"], "output.folder"),
            (["render", PROJECT, "--provider", "ffmpeg"], "argument.no_effect"),
            (["render", PROJECT, "--fps", "29"], "argument.invalid"),
            (["render", PROJECT, "--workers", "0"], "argument.invalid"),
            (["render", PROJECT, "--s", "1"], "argument.invalid"),
            (["render", PROJECT, "--fast"], "argument.unknown"),
            (["render"], "argument.missing"),
            (["render", PROJECT, "--from", "3", "--to", "9"], "moment.outside"),
            (["render", PROJECT, "--from", "3", "--to", "3.001"], "moment.short"),
            (["render", PROJECT, "--from", "1", "--to", "2", "--out", out], "output.full_render"),
            (["cover", PROJECT, "--at", "99"], "moment.outside"),
            (["cover", PROJECT, "--at", "1", "--out", "cover.txt"], "output.file_type"),
            (["recommend", "none"], "project.missing"),
            (["loudness", "none.mp4"], "file.missing"),
            (["init", "Wrong Name"], "project.slug"),
            (["init", "reel", "--projects-root", "."], "project.exists"),
            (["--help"], "command.help"),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.codes(*arguments)[-1], code)
        self.write(motion=None, film=FILM)
        self.assertEqual(self.codes("frames", PROJECT, "--at", "1"), ["frames.motion_only"])
        self.assertEqual(self.codes("render", PROJECT, "--workers", "2")[-1], "argument.no_effect")

    def test_recommendation(self) -> None:
        soft = Clip("soft.mov", 640, 360, 60, 30, 1.0)
        footage = Footage((soft,), ("footage/empty.mp4 is left out of the recommendation: the file is empty",))
        self.write(reel=REEL | {"platform": "instagram", "resolution": "4k"})
        with mock.patch("reelskit.delivery.settings.scan", return_value=footage):
            found = self.codes("recommend", PROJECT)
        self.assertNotIn(GENERAL, found)
        self.assertLessEqual({"footage.few_frames", "footage.soft_crop", "footage.skipped"}, set(found))
        self.assertLessEqual({"platform.width", "platform.bitrate", "recommend.reason", "recommend.choose"}, set(found))

    def test_tools_and_services(self) -> None:
        touch(workspace.EVENTS, b"damaged\n")
        self.assertEqual(self.codes("events"), ["events.damaged"])
        for value, code in (("", "token.missing"), ("abc", "token.short")):
            with mock.patch.dict("os.environ", REELS_WEBHOOK_TOKEN=value):
                self.assertEqual(self.codes("webhook", "serve"), [code])
        found = [*self.codes("doctor"), *self.codes("ci", "--skip-tests")]
        self.assertNotIn(GENERAL, found)
        self.assertIn("doctor.engines", found)

    def test_scores_and_sounds(self) -> None:
        for content, code in (
            ("volume = 1", "score.no_compose"),
            ("def compose():\n    pass", "score.no_sound"),
            ("def compose():\n    return note()", "score.failed"),
            ("def compose(:", "score.failed"),
        ):
            touch(Path("score.py"), content.encode())
            with self.subTest(content), self.assertRaises(ValueError) as caught:
                run_score(Path("score.py"), "film/score.py")
            self.assertEqual(identify(str(caught.exception))[0], code)
        silence = mock.patch("reelskit.film.soundtrack.analyse", return_value=mock.Mock(integrated=-math.inf))
        length = mock.patch("reelskit.film.soundtrack._length", return_value=30)
        with silence, length, self.assertRaises(ValueError) as caught:
            soundtrack.prepare(Audio("song.wav"), Path(), 4, -14)
        self.assertEqual(identify(str(caught.exception))[0], "audio.silent")
        with self.assertRaises(ValueError) as caught:
            soundtrack.cut(Audio("song.wav", start_s=9), 4, 4)
        self.assertEqual(identify(str(caught.exception))[0], "audio.time")

    def test_missing_programs(self) -> None:
        with mock.patch("shutil.which", return_value=None):
            for name in ("ffmpeg", "hyperframes"):
                with self.assertRaises(RuntimeError) as caught:
                    require_provider(name)
                self.assertEqual(identify(str(caught.exception))[0], "provider.unavailable")
            touch(Path("film.mp4"))
            self.assertEqual(self.codes("loudness", "film.mp4"), ["program.missing"])
        self.write(motion=MOTION)
        with mock.patch("importlib.util.find_spec", return_value=None):
            self.assertEqual(self.codes("render", PROJECT), ["packages.missing"])


if __name__ == "__main__":
    unittest.main()
