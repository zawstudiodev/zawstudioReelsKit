from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast
from unittest import mock

from reelskit.motion.camera import Camera
from reelskit.motion.page_texts import PageText, read_texts
from reelskit.motion.spec import MotionSpec
from reelskit.project.proofread import not_reported, proofread
from reelskit.project.spelling import OwnWords, Speller
from reelskit.project.texts import Part, Passage, page_passages, project_texts
from reelskit.schema import SpecError
from support import FONT, scene, touch

FILM = {"duration_s": 6, "size": [1080, 1920], "background": "#000000", "font": FONT}


class ProjectTextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, name: str, content: object) -> Path:
        text = content if isinstance(content, str) else json.dumps(content)
        return touch(self.project / name, text.encode())

    def film(self, **changes: Any) -> Path:
        return self.write("data/film.json", FILM | {"scenes": [scene()]} | changes)

    def test_every_text_of_a_scene_has_its_name_and_second(self) -> None:
        blocks = [{"text": "Zawsze"}, {"text": "blisko"}]
        clip = scene(start=4, end=6, text="", clip={"file": "a.mp4"})
        engine = self.film(scenes=[scene(text="Nowy film"), scene(start=2, end=4, text="", texts=blocks), clip])
        self.assertEqual(
            project_texts(self.project, engine),
            [
                Passage(engine, (Part("scene 1", "Nowy film", 0),)),
                Passage(engine, (Part("scene 2, text 1", "Zawsze", 2),)),
                Passage(engine, (Part("scene 2, text 2", "blisko", 2),)),
            ],
        )

    def test_captions_are_one_text(self) -> None:
        items = [{"start": 0, "end": 1, "text": "Jeden"}, {"start": 61.5, "end": 63, "text": "dwa"}]
        file = self.write("data/captions.json", {"captions": items})
        parts = (Part("caption 1 at 0:00.000", "Jeden", 0), Part("caption 2 at 1:01.500", "dwa", 61.5))
        self.assertEqual(project_texts(self.project, None), [Passage(file, parts)])

    def test_film_names_its_own_captions(self) -> None:
        self.write("data/captions.json", {"captions": [{"start": 0, "end": 1, "text": "Old"}]})
        other = self.write("data/other.json", {"captions": [{"start": 0, "end": 1, "text": "New"}]})
        captions = {"file": other.as_posix(), "size": 60, "y": 1200}
        found = project_texts(self.project, self.film(captions=captions))
        self.assertEqual([(text.file, text.parts[0].text) for text in found[1:]], [(other, "New")])

    def test_each_paragraph_of_a_post_is_a_text(self) -> None:
        file = self.write("publish.md", "\ufeff# Post\r\n\r\nFirst line\nsecond line\n \nLast\n")
        tiktok = self.write("publish.tiktok.md", "Krótko")
        self.assertEqual(
            project_texts(self.project, None),
            [
                Passage(file, (Part("line 1", "# Post"),)),
                Passage(file, (Part("line 3", "First line"), Part("line 4", "second line"))),
                Passage(file, (Part("line 6", "Last"),)),
                Passage(tiktok, (Part("line 1", "Krótko"),)),
            ],
        )

    def test_project_without_texts(self) -> None:
        self.write("publish.md", " \n\n")
        self.assertEqual(project_texts(self.project, None), [])

    def test_post_in_another_encoding(self) -> None:
        touch(self.project / "publish.md", "Żabka".encode("cp1250"))
        with self.assertRaisesRegex(SpecError, r"^publish\.md: is not saved as UTF-8, "):
            project_texts(self.project, None)


class PageTextTests(unittest.TestCase):
    def read(self, *shown: str, unread: bool = False) -> tuple[list[PageText], bool]:
        def ask(time: float, *_: object) -> dict[str, object]:
            return {"boxes": [{"text": shown[int(time / 0.25)]}] if shown else [], "unread": unread}

        spec = MotionSpec(page="film/index.html", duration=max(len(shown), 1) * 0.25, fps=30)
        found = read_texts(spec, cast("Camera", mock.Mock(ask=ask)))
        return list(found.texts), found.unread

    def test_each_text_has_the_moment_when_it_comes(self) -> None:
        texts = [PageText(0, "One"), PageText(0.5, "Two")]
        self.assertEqual(self.read("One", "One", "Two", "One"), (texts, False))
        self.assertEqual(self.read(unread=True), ([], True))

    def test_text_that_is_still_written_is_left_out(self) -> None:
        self.assertEqual(
            self.read("Ne", "New f|", "New film", "End")[0], [PageText(0.5, "New film"), PageText(0.75, "End")]
        )

    def test_place_names_the_part_of_the_film(self) -> None:
        project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        page, texts = Path("film/index.html"), [PageText(0.5, "One"), PageText(2.25, "Two")]
        self.assertEqual(
            [item.parts[0].place for item in page_passages(project, page, texts)], ["0:00.500", "0:02.250"]
        )
        touch(project / "data/timeline.json", b'{"parts": [["intro", 2], ["offer", 3, {"overlap": 0.5}]]}')
        places = [item.parts[0].place for item in page_passages(project, page, texts)]
        self.assertEqual(places, ["scene intro, 0:00.500", "scene offer, 0:02.250"])
        touch(project / "data/timeline.json", b"[")
        self.assertEqual(page_passages(project, page, texts)[0].parts[0].place, "0:00.500")


class ProofreadTests(unittest.TestCase):
    def found(self, *parts: str, name: str = "a.md") -> list[tuple[str, str, str]]:
        passage = Passage(Path(name), tuple(Part(str(number), text) for number, text in enumerate(parts, start=1)))
        mistakes = proofread([passage], Speller(["pl"], {}, OwnWords([])), OwnWords(["no no"]))
        return [(mistake.part.place, mistake.finding.kind, mistake.finding.text) for mistake in mistakes]

    def test_mistakes_that_cross_two_parts(self) -> None:
        self.assertEqual(self.found("„To jest", "nasz", "nasz film”, no", "no"), [("2", "repeated", "nasz nasz")])

    def test_order_follows_the_text(self) -> None:
        self.assertEqual(
            self.found('a  "b"', "c c"), [("1", "space", 'a  "b"'), ("1", "quotes", '"b"'), ("2", "repeated", "c c")]
        )

    def test_page_does_not_repeat_what_a_file_has(self) -> None:
        def mistakes(*texts: str) -> Any:
            passages = [Passage(Path("a"), (Part("1", text),)) for text in texts]
            return proofread(passages, Speller([], {}, OwnWords([])), OwnWords([]))

        fresh = not_reported(mistakes("JEST JEST", "to to", "x to to"), mistakes("Jest jest"))
        self.assertEqual([mistake.finding.text for mistake in fresh], ["to to"])
