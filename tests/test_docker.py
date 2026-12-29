import re
import tomllib
import unittest

from support import ROOT


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class DockerTests(unittest.TestCase):
    def test_every_part_has_a_fixed_version(self) -> None:
        dockerfile = read("Dockerfile")
        self.assertRegex(dockerfile, r"(?m)^FROM python:3\.14\.\d+-slim-\w+@sha256:[0-9a-f]{64}$")
        self.assertRegex(dockerfile, r"(?m)^ARG DEBIAN_SNAPSHOT=\d{8}T\d{6}Z$")
        pins = read("docker/requirements.txt").splitlines()
        self.assertTrue(all(re.fullmatch(r"[a-z0-9-]+==[0-9.]+", pin) for pin in pins))
        motion = tomllib.loads(read("pyproject.toml"))["project"]["optional-dependencies"]["motion"]
        needed = {re.split(r"[<>=]", item)[0] for item in motion}
        self.assertLessEqual(needed, {pin.split("==")[0] for pin in pins})

    def test_the_image_runs_as_a_normal_user_without_private_files(self) -> None:
        self.assertEqual(re.findall(r"(?m)^USER (\S+)$", read("Dockerfile")), ["reels"])
        ignored = read(".dockerignore").splitlines()
        self.assertEqual(ignored[0], "*")
        self.assertNotIn("!work", ignored)
        self.assertLessEqual({"**/work", "**/.env", "**/cookies.txt", "**/out"}, set(ignored))
        copied = re.findall(r"(?m)^COPY (.+) \S+$", read("Dockerfile"))
        self.assertNotIn(".", " ".join(copied).split())

    def test_results_go_to_the_mounted_work_folder(self) -> None:
        self.assertEqual(tomllib.loads(read("docker/reels.toml")), {"output": "work/results"})


if __name__ == "__main__":
    unittest.main()
