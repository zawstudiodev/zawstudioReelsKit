import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from reelskit.agents.skills import SKILLS_DIR
from reelskit.cli.app import build_parser
from reelskit.film.spec import FilmSpec
from reelskit.project import cut_list
from support import ROOT, touch

FOLDER = ROOT / SKILLS_DIR / "reel-podcast-clips"
MOMENTS = ["No.", "From", "To", "Length", "Title", "Reason", "Flag"]
CUT_CLIP = 2


class Sentence(NamedTuple):
    start: float
    end: float
    who: str
    words: str


class Part(NamedTuple):
    start: float
    end: float


def table(text: str, heading: str) -> list[list[str]]:
    """Return the cells of the first table below a heading, with its header and without the line of dashes."""
    section = re.split(rf"\n##+ (?:\d\. )?{re.escape(heading)}\n", text)[1].partition("\n##")[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[:1] + lines[2:]]


def block(text: str, heading: str) -> str:
    return text.partition(f"\n## {heading}\n")[2].partition("```json\n")[2].partition("```")[0]


def heard(parts: list[Part], talk: list[Sentence]) -> list[Sentence]:
    """Return the sentences that a clip touches, also when it cuts one of them."""
    return [line for line in talk if any(line.start < part.end and line.end > part.start for part in parts)]


def commands() -> set[str]:
    return set(re.findall(r"^    (\w+)", build_parser().format_help(), re.MULTILINE))


class PodcastSkillTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = (FOLDER / "SKILL.md").read_text(encoding="utf-8")
        self.example = (FOLDER / "references/example-clips.md").read_text(encoding="utf-8")
        lines = table(self.example, "Transcript")[1:]
        self.talk = [Sentence(float(start), float(end), who, words) for start, end, who, words in lines]
        self.moments = table(self.example, "Moments")[1:]
        self.needs = {
            alone: needed for alone, _, needed in table(self.example, "Sentences that sound different alone")[1:]
        }
        cuts = json.loads(block(self.example, "Cut list of clip 2"))["cuts"]
        self.cut_parts = [Part(cut["from"], cut["to"]) for cut in cuts]
        self.clips = {
            int(row[0]): self.cut_parts if int(row[0]) == CUT_CLIP else [Part(float(row[1]), float(row[2]))]
            for row in self.moments
        }

    def missing(self, parts: list[Part]) -> list[str]:
        """Return the sentences that a clip needs, because one of its sentences sounds different without them."""
        said = [line.words for line in heard(parts, self.talk)]
        return [self.needs[words] for words in said if words in self.needs and self.needs[words] not in said]

    def questions(self, parts: list[Part]) -> set[str]:
        """Return the question before each sentence of the guest in a clip."""
        asked = [line for line in self.talk if line.who == "H"]
        guest = [line for line in heard(parts, self.talk) if line.who == "G"]
        return {[line.words for line in asked if line.start < answer.start][-1] for answer in guest}

    def test_the_skill_and_the_example_have_the_same_table(self) -> None:
        self.assertEqual(table(self.skill, "Moments")[0], MOMENTS)
        self.assertEqual(table(self.example, "Moments")[0], MOMENTS)
        self.assertGreaterEqual(len(self.moments), 3)
        for row in self.moments:
            with self.subTest(row[4]):
                self.assertEqual(len(row), len(MOMENTS))
                self.assertTrue(all(row))

    def test_no_clip_cuts_a_sentence(self) -> None:
        for number, parts in self.clips.items():
            for line in heard(parts, self.talk):
                with self.subTest(clip=number, sentence=line.words):
                    self.assertTrue(any(part.start < line.start and line.end < part.end for part in parts))

    def test_length_is_the_sum_of_the_parts(self) -> None:
        for row in self.moments:
            parts = self.clips[int(row[0])]
            with self.subTest(row[4]):
                self.assertEqual((parts[0].start, parts[-1].end), (float(row[1]), float(row[2])))
                self.assertEqual(row[3].split(" s")[0], f"{sum(part.end - part.start for part in parts):.1f}")

    def test_a_clip_stays_in_one_answer_and_in_its_order(self) -> None:
        for number, parts in self.clips.items():
            with self.subTest(clip=number):
                self.assertEqual(len(self.questions(parts)), 1)
                self.assertEqual(parts, sorted(parts))

    def test_a_flagged_sentence_keeps_the_one_that_explains_it(self) -> None:
        said = {line.words for line in self.talk}
        self.assertLessEqual(self.needs.keys() | set(self.needs.values()), said)
        for row in self.moments:
            parts = self.clips[int(row[0])]
            with self.subTest(row[4]):
                self.assertEqual(self.missing(parts), [])
                if any(line.words in self.needs for line in heard(parts, self.talk)):
                    self.assertNotEqual(row[6], "none")

    def test_refused_clips_break_one_of_the_rules(self) -> None:
        refused = table(self.example, "Refused")[1:]
        self.assertGreaterEqual(len(refused), 3)
        for times, title, _ in refused:
            parts = [Part(*map(float, part.split("-"))) for part in times.split(", ")]
            with self.subTest(title):
                self.assertTrue(self.missing(parts) or len(self.questions(parts)) > 1)

    def test_cut_list_and_film_of_the_example_can_be_read(self) -> None:
        with TemporaryDirectory() as folder:
            project = Path(folder)
            touch(cut_list.path_of(project), block(self.example, "Cut list of clip 2").encode())
            cuts = cut_list.load(project)
        film = FilmSpec.from_dict(json.loads(block(self.example, "Film of clip 2")))
        self.assertTrue(cuts[1].note)
        self.assertAlmostEqual(film.duration_s, sum(cut.to - cut.from_ for cut in cuts))

    def test_every_step_names_its_commands_and_says_if_it_is_needed(self) -> None:
        steps = table(self.skill, "Steps")[1:]
        self.assertEqual([row[0][0] for row in steps], [str(number) for number in range(1, 9)])
        for name, _, command, needed in steps:
            with self.subTest(name):
                self.assertRegex(needed, r"\b(yes|optional)\b")
                self.assertRegex(command, r"^(`reels |none)")
        self.assertLessEqual(set(re.findall(r"`reels (\w+)", self.skill)), commands())

    def test_consent_is_asked_first(self) -> None:
        self.assertIn("agree to short clips", table(self.skill, "Ask first")[1][0])
        self.assertIn("Never change what the guest meant", self.skill)


if __name__ == "__main__":
    unittest.main()
