import unittest

from support import ROOT, load_script

readme_install = load_script("readme_install")


class ReadmeInstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_every_system_installs_programs_and_renders_the_sample(self) -> None:
        for system in readme_install.HEADINGS:
            with self.subTest(system=system):
                programs = " ".join(readme_install.commands(self.readme, system, "programs")).lower()
                project = readme_install.commands(self.readme, system, "project")
                self.assertIn("ffmpeg", programs)
                self.assertIn("python", programs)
                self.assertIn('pip install -e ".[motion]"', " ".join(project))
                self.assertIn("reels render templates/project", project[-1])

    def test_windows_stops_at_the_first_failed_command(self) -> None:
        for line in readme_install.commands(self.readme, "windows", "project"):
            self.assertTrue(line.startswith("call ") and line.endswith("|| exit /b 1"))

    def test_questions_are_answered(self) -> None:
        self.assertEqual(readme_install.unattended("sudo apt install ffmpeg"), "sudo apt install -y ffmpeg")
        self.assertIn("--accept-package-agreements", readme_install.unattended("winget install Gyan.FFmpeg"))

    def test_block_of_another_section_is_not_used(self) -> None:
        with self.assertRaisesRegex(ValueError, "### Linux"):
            readme_install.code_block("\n### Linux\n\n## Commands\n\n```sh\nls\n```\n", "### Linux")


if __name__ == "__main__":
    unittest.main()
