import json

from live_support import LiveTestCase
from reelskit.project import blocks


class CatalogueTests(LiveTestCase):
    def test_every_block_stays_in_the_safe_area_of_a_new_project(self) -> None:
        self.reels("init", "demo")
        project = self.root / "work/projects/demo"
        imports, scenes = [], []
        for index, block in enumerate(blocks.catalogue()):
            self.reels("blocks", "add", block.name, project)
            imports.append(f"import {{ {block.function} }} from './blocks/{block.name}.js';")
            scenes.append(f"{block.function}(stage, {{ at: {index * 3}, duration: 3 }})")
        seconds = 3 * len(scenes)
        script = "\n".join(
            [
                "import { createFilm } from 'motion';",
                *imports,
                "const stage = document.getElementById('stage');",
                f"createFilm({{ duration: {seconds}, scenes: [{', '.join(scenes)}], ready: document.fonts.ready }});",
            ]
        )
        (project / "film/film.js").write_text(script, encoding="utf-8")
        for name, key in (("motion.json", "duration"), ("reel.json", "duration_s")):
            path = project / "data" / name
            content = json.loads(path.read_text(encoding="utf-8")) | {key: seconds}
            path.write_text(json.dumps(content), encoding="utf-8")
        self.assertIn("safe area", self.reels("check", project, "--deep"))
