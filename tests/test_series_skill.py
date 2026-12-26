import re
import unittest
from typing import NamedTuple

from reelskit.agents.skills import SKILLS_DIR
from reelskit.standards import READING_SPEED_CPS
from support import ROOT

FOLDER = ROOT / SKILLS_DIR / "reel-series-planner"
FILMS = 8
TOPICS = range(3, 6)
WORDS = range(3, 7)
OPENING_S = 2
LENGTHS = {15, 30, 60}
GOALS = {"reach", "leads", "portfolio"}


class Film(NamedTuple):
    number: str
    name: str
    topic: str
    goal: str
    opening: str
    kind: str
    shots: list[str]
    length: str


def rows(text: str, heading: str) -> list[list[str]]:
    """Return the cells of the first table below a heading, without its header."""
    section = text.partition(f"\n## {heading}\n")[2].partition("\n## ")[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def film(cells: list[str]) -> Film:
    number, name, topic, goal, opening, shots, length = cells
    found = re.fullmatch(r'"(.+)" \((\w+)\)', opening)
    assert found is not None, opening
    return Film(number, name, topic, goal, found[1], found[2], shots.split(", "), length)


class SeriesPlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
        self.example = (FOLDER / "references/example-plan.md").read_text(encoding="utf-8")
        self.films = [film(cells) for cells in rows(self.example, "Films")]
        self.blocks = rows(self.example, "Recording plan")

    def test_example_has_eight_films_and_three_to_five_topics(self) -> None:
        self.assertEqual([film.number for film in self.films], [str(number) for number in range(1, FILMS + 1)])
        self.assertEqual(len({film.name for film in self.films}), FILMS)
        topics = {cells[0].partition(":")[0] for cells in rows(self.example, "Topics")}
        self.assertIn(len(topics), TOPICS)
        self.assertEqual({film.topic for film in self.films}, topics)

    def test_every_film_has_one_goal_and_a_length_of_the_brief(self) -> None:
        for film in self.films:
            with self.subTest(film.name):
                self.assertIn(film.goal.partition(":")[0], GOALS)
                self.assertIn(int(film.length.removesuffix(" s")), LENGTHS)

    def test_openings_follow_the_rules_of_the_hook_writer(self) -> None:
        writer = (FOLDER.parent / "reel-hook-writer/SKILL.md").read_text(encoding="utf-8")
        kinds = {cells[0] for cells in rows(writer, "Ten kinds")}
        for film in self.films:
            with self.subTest(film.opening):
                self.assertIn(film.kind, kinds)
                self.assertIn(len(film.opening.split()), WORDS)
                self.assertLessEqual(len(film.opening) / READING_SPEED_CPS, OPENING_S)
        for film, after in zip(self.films, self.films[1:], strict=False):
            self.assertNotEqual(film.kind, after.kind)

    def test_every_shot_is_recorded_once_for_the_films_that_need_it(self) -> None:
        planned = [shot for cells in self.blocks for shot in cells[4].split(", ")]
        self.assertEqual(sorted(planned, key=int), [cells[0] for cells in rows(self.example, "Shots")])
        self.assertEqual({shot for film in self.films for shot in film.shots}, set(planned))
        for cells in self.blocks:
            with self.subTest(block=cells[0]):
                needed = [film.number for film in self.films if set(film.shots) & set(cells[4].split(", "))]
                self.assertEqual(cells[5].split(", "), needed)

    def test_tables_of_the_skill_and_the_example_have_the_same_columns(self) -> None:
        for column in ("Goal | Opening | Needed shots | Length", "Place | Clothes | Light and sound | Shots | Films"):
            self.assertIn(column, self.skill)
            self.assertIn(column, self.example)

    def test_approval_comes_before_the_first_project(self) -> None:
        approval = self.skill.index(
            "Do not run `reels init` and do not start a recording day before this line is there."
        )
        self.assertGreater(self.skill.index("```sh\nreels init"), approval)
        self.assertIn("Silence is not a yes.", self.skill)

    def test_claims_need_a_source_and_a_date(self) -> None:
        self.assertIn("| Claim | Who says it | Link or person | Date | Used in |", self.skill)
        self.assertNotRegex(self.example, r"\d+ ?%|\d+ (?:views|followers|customers)")


if __name__ == "__main__":
    unittest.main()
