from __future__ import annotations

import contextlib
import tempfile
import unittest
from pathlib import Path

from reelskit.project import series
from reelskit.project.scaffold import write_json
from reelskit.project.status import save_status
from reelskit.standards import SERIES_LENGTH_SPREAD_S


class SeriesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.projects = Path("work") / "projects"
        self.series = series.create(series.home_of(self.projects), "tips", "Short tips")
        self.ending = self.series.folder / "shared" / "film" / "ending.js"
        self.ending.write_text("show('{{number}}: {{title}}')", encoding="utf-8")

    def episode(self) -> Path:
        episode = series.next_episode(self.series)
        project = self.projects / series.episode_name(self.series, episode["number"])
        (project / "data").mkdir(parents=True)
        (project / "brief.md").write_text("# brief\n", encoding="utf-8")
        series.join(self.series, episode, project)
        return project

    def test_episode_seven_starts_with_its_number_and_the_shared_look(self) -> None:
        self.series.episodes.extend({"number": number, "project": f"old-{number}"} for number in range(1, 7))
        self.series.episodes.append({"number": 7, "title": "Light", "planned": "2027-01-10"})
        project = self.episode()
        self.assertEqual(project.name, "tips-07")
        self.assertEqual((project / "film" / "ending.js").read_text(encoding="utf-8"), "show('7: Light')")
        self.assertIn("episode 7: Light", (project / "brief.md").read_text(encoding="utf-8"))

    def test_published_and_hand_changed_episodes_stay_without_a_question(self) -> None:
        published, edited, plain = self.episode(), self.episode(), self.episode()
        save_status(published, "published")
        (edited / "film" / "ending.js").write_text("mine", encoding="utf-8")
        self.ending.write_text("bye {{number}}", encoding="utf-8")
        offered = series.update(self.series, self.projects)
        self.assertEqual([change.held for change in offered], ["published", "changed by hand", ""])
        self.assertEqual((plain / "film" / "ending.js").read_text(encoding="utf-8"), "show('3: ')")
        series.update(self.series, self.projects, apply=True)
        self.assertEqual((plain / "film" / "ending.js").read_text(encoding="utf-8"), "bye 3")
        self.assertEqual((published / "film" / "ending.js").read_text(encoding="utf-8"), "show('1: ')")
        self.assertEqual((edited / "film" / "ending.js").read_text(encoding="utf-8"), "mine")
        series.update(self.series, self.projects, include=[published.name], apply=True)
        self.assertEqual((published / "film" / "ending.js").read_text(encoding="utf-8"), "bye 1")

    def test_check_names_the_episode_that_differs(self) -> None:
        usual = 15
        for seconds, color in ((usual, "#fff"), (usual, "#fff"), (usual + SERIES_LENGTH_SPREAD_S + 1, "#000")):
            project = self.episode()
            (project / "film" / "style.css").write_text(f"a {{ color: {color}; }}", encoding="utf-8")
            write_json(project / "data" / "reel.json", {"duration_s": seconds})
        problems = series.differences(series.traits(self.series, self.projects))
        self.assertEqual({problem.split(":")[0] for problem in problems}, {"tips-03"})
        self.assertEqual(len(problems), 2)

    def test_shared_files_stay_in_the_sources(self) -> None:
        (self.series.folder / "shared" / "status.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.series.shared_files()


if __name__ == "__main__":
    unittest.main()
