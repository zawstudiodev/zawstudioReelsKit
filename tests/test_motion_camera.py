import unittest

from reelskit.motion.camera import Camera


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


if __name__ == "__main__":
    unittest.main()
