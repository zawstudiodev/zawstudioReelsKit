import unittest
from unittest import mock

from reelskit.motion.camera import CAPTURE_ATTEMPTS, CHROMIUM_FIX, Camera, MotionError
from reelskit.motion.spec import MotionSpec


class FakeCamera(Camera):
    """Camera without a browser. The picture changes only during the first second."""

    def __init__(self) -> None:
        self.shots: list[float] = []

    def shoot(self, time: float) -> bytes:
        self.shots.append(time)
        return str(min(time, 1.0)).encode()


class BrowserTests(unittest.TestCase):
    def start(self, system: str, message: str) -> str:
        playwright = mock.Mock()
        playwright.chromium.launch.side_effect = Exception(message)
        with mock.patch("sys.platform", system), self.assertRaises(MotionError) as caught:
            Camera(playwright, "http://127.0.0.1", MotionSpec("a.html", 1))
        return str(caught.exception)

    def test_missing_browser_gives_the_command_for_each_system(self) -> None:
        for system, fix in (*CHROMIUM_FIX.items(), ("freebsd", CHROMIUM_FIX["linux"])):
            with self.subTest(system=system):
                message = self.start(system, "BrowserType.launch: Executable doesn't exist at .../chrome")
                self.assertEqual(message, f"Chromium is not installed. Run: {fix}")

    def test_browser_that_does_not_start_keeps_the_reason(self) -> None:
        message = self.start("linux", "BrowserType.launch: Host system is missing dependencies")
        self.assertIn("does not start. Run: playwright install --with-deps chromium", message)
        self.assertIn("Host system is missing dependencies", message)


class ExposureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.camera = FakeCamera()

    def test_moving_frame_keeps_every_sample_in_order(self) -> None:
        self.assertEqual(self.camera.expose([0.1, 0.2, 0.3, 0.4]), [b"0.1", b"0.2", b"0.3", b"0.4"])
        self.assertEqual(sorted(self.camera.shots), [0.1, 0.2, 0.3, 0.4])

    def test_still_frame_is_captured_only_twice(self) -> None:
        self.assertEqual(self.camera.expose([2.0, 2.1, 2.2, 2.3]), [b"1.0"] * 4)
        self.assertEqual(self.camera.shots, [2.0, 2.3])

    def test_single_sample_is_captured_once(self) -> None:
        self.assertEqual(self.camera.expose([0.5]), [b"0.5"])


class RefusedScreenshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.camera = Camera.__new__(Camera)
        self.page, self.session = mock.Mock(), mock.Mock()
        self.camera._page, self.camera._session, self.camera._clip = self.page, self.session, {}

    def test_refused_screenshot_is_taken_again(self) -> None:
        self.session.send.side_effect = [Exception("Unable to capture screenshot"), {"data": "b2s="}]
        self.assertEqual(self.camera.shoot(1), b"ok")
        self.page.evaluate.assert_called_once()

    def test_lasting_refusal_is_explained(self) -> None:
        self.session.send.side_effect = Exception("Unable to capture screenshot")
        with self.assertRaisesRegex(MotionError, "cannot capture 1.5 s of the film: Unable"):
            self.camera.photograph(1.5)
        self.assertEqual(self.session.send.call_count, CAPTURE_ATTEMPTS)

    def test_page_that_fails_during_the_film_is_explained(self) -> None:
        self.page.evaluate.side_effect = Exception("card is not defined")
        with self.assertRaisesRegex(MotionError, "failed at 2 s: card is not defined"):
            self.camera.shoot(2)
        self.session.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
