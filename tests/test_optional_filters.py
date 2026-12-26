import subprocess
import unittest
from unittest import mock

from reelskit import doctor, optional_filters
from reelskit.optional_filters import ALLOWS, OptionalFilter


class OptionalFilterTests(unittest.TestCase):
    def examine(self, *available: str, code: int = 0) -> dict[str, OptionalFilter]:
        result = subprocess.CompletedProcess[bytes]([], code)
        with mock.patch("subprocess.run", return_value=result):
            return {item.name: item for item in optional_filters.examine(available)}

    def test_every_filter_of_the_issue_has_a_state_and_a_use(self) -> None:
        found = self.examine("zscale", "libvmaf", "scale")
        self.assertEqual(list(found), ["vidstabdetect", "zscale", "libvmaf", "libplacebo", "whisper"])
        states = {name: item.state for name, item in found.items()}
        self.assertEqual({name for name, state in states.items() if state == "ready"}, {"zscale", "libvmaf"})
        self.assertEqual(set(states.values()), {"ready", "missing"})
        self.assertTrue(all(item.allows for item in found.values()))

    def test_libplacebo_is_ready_only_when_it_converts_a_picture(self) -> None:
        self.assertEqual(self.examine(*ALLOWS)["libplacebo"].state, "ready")
        broken = self.examine(*ALLOWS, code=1)["libplacebo"]
        self.assertEqual((broken.state, broken.in_build), ("missing", True))
        for error in (OSError("gone"), subprocess.TimeoutExpired("ffmpeg", 20)):
            with self.subTest(error=error), mock.patch("subprocess.run", side_effect=error):
                self.assertFalse(optional_filters.examine(["libplacebo"])[0].ready)
                self.assertFalse(optional_filters.examine(["libplacebo"])[3].ready)

    def test_names_come_from_the_list_of_ffmpeg(self) -> None:
        listing = " ... vidstabdetect     V->V       Extract.\n .S zscale            V->V       Resize.\n"
        with (
            mock.patch("subprocess.run", return_value=mock.Mock(stdout=listing)),
            mock.patch("shutil.which", return_value="ffmpeg"),
        ):
            found = {item.name for item in doctor.check_filters() if item.ready}
        self.assertEqual(found, {"vidstabdetect", "zscale"})

    def test_nothing_is_started_without_ffmpeg(self) -> None:
        with mock.patch("subprocess.run") as run, mock.patch("shutil.which", return_value=None):
            self.assertFalse(any(item.ready for item in doctor.check_filters()))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
