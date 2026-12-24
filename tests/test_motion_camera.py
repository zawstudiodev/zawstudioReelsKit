import unittest
from unittest import mock

from reelskit.motion import camera as motion_camera
from reelskit.motion.camera import CAPTURE_ATTEMPTS, Camera, MotionError


class FakeCamera(Camera):
    """Camera without a browser. The picture changes only during the first second."""

    def __init__(self) -> None:
        self.shots: list[float] = []

    def shoot(self, time: float) -> bytes:
        self.shots.append(time)
        return str(min(time, 1.0)).encode()


class PageStartTests(unittest.TestCase):
    def setUp(self) -> None:
        self.playwright = mock.Mock()
        self.browser = self.playwright.chromium.launch.return_value
        self.page = self.browser.new_page.return_value

    def start(self) -> None:
        Camera(self.playwright, "http://127.0.0.1:5000/film/index.html", mock.Mock(width=1080, height=1920))

    def emit(self, event: str, value: object) -> None:
        for name, listener in [call.args for call in self.page.on.call_args_list]:
            if name == event:
                listener(value)

    def test_ready_that_never_ends_names_the_open_requests(self) -> None:
        requests = [mock.Mock(url=f"https://example.com/{name}.json") for name in ("slow", "loaded", "late")]

        def evaluate(script: str, limit: int = 0) -> bool:
            if "film.ready" in script:
                self.assertEqual(limit, 1500)
                for request in requests[:opened]:
                    self.emit("request", request)
                self.emit("requestfinished", requests[1])
            return False

        self.page.evaluate.side_effect = evaluate
        for opened, hint in (
            (0, "No request is open, so check the promises in ready"),
            (3, "Check the requests that are still open: https://example.com/late.json, https://example.com/slow.json"),
        ):
            with (
                self.subTest(opened=opened),
                mock.patch.object(motion_camera, "READY_TIMEOUT_MS", 1500),
                self.assertRaises(MotionError) as error,
            ):
                self.start()
            message = "the film page did not start: window.film.ready did not finish within 1.5 s. "
            self.assertEqual(str(error.exception), message + hint)

    def test_rejected_ready_keeps_its_reason_next_to_other_errors(self) -> None:
        def evaluate(script: str, limit: int = 0) -> None:
            if "film.ready" in script:
                for problem in problems:
                    self.emit("pageerror", problem)
                raise ValueError("Page.evaluate: Error: no data")

        self.page.evaluate.side_effect = evaluate
        for problems, expected in (
            ([], "Page.evaluate: Error: no data"),
            (["no data"], "no data"),
            (["bad scene"], "bad scene; Page.evaluate: Error: no data"),
        ):
            with self.subTest(problems=problems), self.assertRaises(MotionError) as error:
                self.start()
            self.assertEqual(str(error.exception), f"the film page did not start: {expected}")

    def test_page_that_does_not_load_names_the_open_requests(self) -> None:
        def goto(url: str, timeout: int) -> None:
            for request in requests:
                self.emit("request", request)
            raise ValueError("Page.goto: Timeout 30000ms exceeded.\nCall log:\n  - navigating")

        self.page.goto.side_effect = goto
        reason = "the film page did not start: Page.goto: Timeout 30000ms exceeded."
        script = mock.Mock(url="https://example.com/slow.js")
        for requests, expected in (
            ([], reason),
            ([script], f"{reason} Check the requests that are still open: https://example.com/slow.js"),
        ):
            with self.subTest(requests=requests), self.assertRaises(MotionError) as error:
                self.start()
            self.assertEqual(str(error.exception), expected)

    def test_browser_is_closed_after_every_failed_start(self) -> None:
        self.start()
        self.browser.close.assert_not_called()
        for step in (
            self.browser.new_page,
            self.page.goto,
            self.page.evaluate,
            self.page.wait_for_function,
            self.page.context.new_cdp_session,
        ):
            with self.subTest(step=step), mock.patch.object(step, "side_effect", ValueError("no page")):
                self.assertRaisesRegex(Exception, "no page", self.start)
                self.browser.close.assert_called_once_with()
            self.browser.close.reset_mock()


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
