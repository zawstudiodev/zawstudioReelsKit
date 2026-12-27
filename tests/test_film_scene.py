import subprocess
import sys
import unittest

from support import ROOT


class SceneImports(unittest.TestCase):
    def test_each_film_module_can_be_imported_first(self) -> None:
        for name in ("scene", "ratios", "spec"):
            with self.subTest(name):
                code = f"import sys; sys.path.insert(0, sys.argv[1]); import reelskit.film.{name}"
                subprocess.run([sys.executable, "-c", code, str(ROOT / "src")], check=True)

    def test_the_parts_of_a_scene_do_not_need_the_film(self) -> None:
        code = "import sys; sys.path.insert(0, sys.argv[1]); import reelskit.film.scene; print(*sys.modules)"
        found = subprocess.run(
            [sys.executable, "-c", code, str(ROOT / "src")], check=True, capture_output=True, text=True
        )
        self.assertNotIn("reelskit.film.spec", found.stdout.split())
        self.assertNotIn("reelskit.film.ratios", found.stdout.split())


if __name__ == "__main__":
    unittest.main()
