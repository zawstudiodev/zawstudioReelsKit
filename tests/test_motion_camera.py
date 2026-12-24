import unittest
from unittest import mock

from reelskit.motion.camera import CAPTURE_ATTEMPTS, SEEK_TIMEOUT_MS, Camera, MotionError


class FakeCamera(Camera):
    """Camera without a browser. The picture changes only during the first second."""

    def __init__(self) -> None:
        self.shots: list[float] = []

    def shoot(self, time: float) -> bytes:
        self.shots.append(time)
        return str(min(time, 1.0)).encode()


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
        self.session = mock.Mock()
        self.camera._page, self.camera._session, self.camera._clip = mock.Mock(), self.session, {}
        self.seek = self.enterContext(mock.patch.object(self.camera, "_seek"))

    def test_refused_screenshot_is_taken_again(self) -> None:
        self.session.send.side_effect = [Exception("Unable to capture screenshot"), {"data": "b2s="}]
        self.assertEqual(self.camera.shoot(1), b"ok")
        self.seek.assert_called_once_with(1)

    def test_lasting_refusal_is_explained(self) -> None:
        self.session.send.side_effect = Exception("Unable to capture screenshot")
        with self.assertRaisesRegex(MotionError, "cannot capture 1.5 s of the film: Unable"):
            self.camera.photograph(1.5)
        self.assertEqual(self.session.send.call_count, CAPTURE_ATTEMPTS)

    def test_page_that_fails_during_the_film_is_not_captured(self) -> None:
        self.seek.side_effect = MotionError("the film page failed at 2 s")
        with self.assertRaisesRegex(MotionError, "failed at 2 s"):
            self.camera.shoot(2)
        self.session.send.assert_not_called()


class SeekTests(unittest.TestCase):
    def setUp(self) -> None:
        self.camera = Camera.__new__(Camera)
        self.camera._session = self.session = mock.Mock()

    def test_page_gets_the_moment_and_a_time_limit(self) -> None:
        self.session.send.return_value = {"result": {"type": "undefined"}}
        self.camera._seek(1.25)
        command = {"expression": "void window.film.seek(1.25)", "timeout": SEEK_TIMEOUT_MS}
        self.session.send.assert_called_once_with("Runtime.evaluate", command)

    def test_error_of_the_page_is_explained(self) -> None:
        for thrown, reason in (
            ({"exception": {"description": "ReferenceError: card is not defined"}}, "ReferenceError: card is not"),
            ({"exception": {"type": "string", "value": "no card"}}, "no card"),
            ({}, "Uncaught"),
        ):
            self.session.send.return_value = {"result": {}, "exceptionDetails": {"text": "Uncaught"} | thrown}
            with self.subTest(reason), self.assertRaisesRegex(MotionError, f"failed at 2 s: {reason}"):
                self.camera._seek(2)

    def test_endless_loop_is_named(self) -> None:
        self.session.send.side_effect = Exception("Protocol error (Runtime.evaluate): Execution was terminated")
        with self.assertRaisesRegex(MotionError, "needs more than 30 s to draw 2 s of the film, look for an endless"):
            self.camera._seek(2)

    def test_closed_browser_keeps_its_own_message(self) -> None:
        self.session.send.side_effect = Exception("Target closed")
        with self.assertRaisesRegex(MotionError, "failed at 2 s: Target closed"):
            self.camera._seek(2)


if __name__ == "__main__":
    unittest.main()
