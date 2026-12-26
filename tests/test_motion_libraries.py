import unittest

from reelskit.motion import libraries


class MissingLibraryTests(unittest.TestCase):
    def test_known_file_names_its_source(self) -> None:
        for path, expected in {
            "vendor/gsap.min.js": "the kit does not contain GSAP. Take gsap.min.js from the folder dist of the npm "
            "package gsap and put it at this path",
            "../lib/SplitText.js": "the kit does not contain GSAP. Take SplitText.js from the folder dist of the npm "
            "package gsap and put it at this path",
            "anime.esm.min.js": "the kit does not contain anime.js. Take anime.esm.min.js from the folder "
            "dist/bundles of the npm package animejs and put it at this path",
        }.items():
            with self.subTest(path):
                self.assertEqual(libraries.where_to_get(path), expected)

    def test_other_files_get_no_advice(self) -> None:
        for path in ("film.js", "gsap.min.js/logo.svg", "my-gsap.js", "gsap.json", "anime.js", "AnimePlugin.js"):
            with self.subTest(path):
                self.assertEqual(libraries.where_to_get(path), "")


if __name__ == "__main__":
    unittest.main()
