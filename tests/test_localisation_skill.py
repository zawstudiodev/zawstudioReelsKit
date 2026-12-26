import re
import unittest
from typing import NamedTuple

from reelskit.agents.skills import SKILLS_DIR
from reelskit.film.spec import FilmSpec
from reelskit.film.validation import overlapping_texts, validate_film
from reelskit.standards import LAYOUT_SIZE, POLISH_READING_SPEED_CPS, READING_SPEED_CPS
from support import ROOT

FOLDER = ROOT / SKILLS_DIR / "reel-localisation"
FONT = "examples/assets/fonts/ArchivoBlack-Regular.ttf"
SCENE_S = 3
TITLE_Y, CAPTION_Y = 640, 1120
ONE_LETTER_END = re.compile(r"(^|\s)[aiouwz]$", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


class Line(NamedTuple):
    scene: int
    where: str
    size: int
    polish: str
    english: str
    state: str


def rows(text: str, heading: str) -> list[list[str]]:
    """Return the cells of the first table below a heading, without its header."""
    section = text.partition(f"\n## {heading}\n")[2].partition("\n## ")[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def broken(text: str) -> str:
    return text.replace(" / ", "\n")


def line(cells: list[str]) -> Line:
    scene, where, size, polish, english, state = cells
    return Line(int(scene), where, int(size), broken(polish), broken(english), state)


def film(texts: list[tuple[int, int, int, str]]) -> FilmSpec:
    """Build a text film from the scene, the size, the height and the words of each text."""
    scenes = [
        {"start": (scene - 1) * SCENE_S, "end": scene * SCENE_S, "size": size, "y": y, "text": text}
        for scene, size, y, text in texts
    ]
    return FilmSpec.from_dict(
        {
            "duration_s": max(scene for scene, *_ in texts) * SCENE_S,
            "size": list(LAYOUT_SIZE),
            "background": "#14120F",
            "font": FONT,
            "scenes": scenes,
        }
    )


class LocalisationSkillTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
        self.example = (FOLDER / "references/example-texts.md").read_text(encoding="utf-8")
        self.lines = [line(cells) for cells in rows(self.example, "Texts")]

    def problems(self, language: str) -> list[str]:
        spec = film(
            [
                (text.scene, text.size, TITLE_Y if text.where == "title" else CAPTION_Y, getattr(text, language))
                for text in self.lines
            ]
        )
        return validate_film(spec, ROOT) + overlapping_texts(spec, ROOT)

    def test_both_versions_of_the_example_fit(self) -> None:
        for language in ("polish", "english"):
            with self.subTest(language):
                self.assertEqual(self.problems(language), [])

    def test_first_tries_of_the_example_are_found_without_a_render(self) -> None:
        tries = rows(self.example, "What did not fit at first")
        self.assertGreaterEqual(len(tries), 3)
        for scene, size, text, message in tries:
            with self.subTest(text):
                problems = validate_film(film([(int(scene), int(size), TITLE_Y, broken(text))]), ROOT)
                self.assertIn(message, " ".join(problems))

    def test_names_stay_in_the_same_lines(self) -> None:
        section = self.example.partition("\n## Names that stay\n")[2].partition("\n## ")[0]
        names = re.findall(r"^- (.+)$", section, re.MULTILINE)
        self.assertTrue(names)
        for name in names:
            with self.subTest(name):
                kept = [(text.scene, text.where) for text in self.lines if name in text.polish]
                self.assertTrue(kept)
                self.assertEqual([(text.scene, text.where) for text in self.lines if name in text.english], kept)

    def test_numbers_are_the_same_in_both_versions(self) -> None:
        for text in self.lines:
            with self.subTest(text.polish):
                polish = [number.replace(",", ".") for number in NUMBER.findall(text.polish)]
                self.assertEqual(NUMBER.findall(text.english), polish)
                self.assertIsNone(re.search(r"\d\.\d", text.polish))

    def test_captions_can_be_read_in_their_scene(self) -> None:
        for text in self.lines:
            if text.where == "caption":
                with self.subTest(text.polish):
                    self.assertLessEqual(len(text.polish), POLISH_READING_SPEED_CPS * SCENE_S)
                    self.assertLessEqual(len(text.english), READING_SPEED_CPS * SCENE_S)

    def test_no_polish_line_ends_with_a_one_letter_word(self) -> None:
        for text in self.lines:
            for part in text.polish.splitlines():
                with self.subTest(part):
                    self.assertIsNone(ONE_LETTER_END.search(part))

    def test_every_decision_is_explained(self) -> None:
        marked = {f"{text.scene}, {text.where}" for text in self.lines if text.state == "decision"}
        self.assertEqual({text.state for text in self.lines}, {"ok", "decision"})
        self.assertEqual({cells[0] for cells in rows(self.example, "Decisions")}, marked)

    def test_the_fit_and_the_native_speaker_come_before_the_render(self) -> None:
        limits = f"{READING_SPEED_CPS} characters per second, {POLISH_READING_SPEED_CPS} in Polish"
        self.assertIn(limits, self.skill)
        for heading in ("Find what does not fit, before the render", "A native speaker has the last word"):
            self.assertIn(f"\n## {heading}\n", self.skill)
        self.assertIn("**Until then the film is a draft:** do not render the final version", self.skill)


if __name__ == "__main__":
    unittest.main()
