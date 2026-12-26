import unittest

from reelskit.delivery.stills import grid_part


class GridPartTests(unittest.TestCase):
    def test_grid_shows_the_middle_of_the_picture(self) -> None:
        for size, part in (
            ((1080, 1920), (0, 240, 1080, 1680)),
            ((1080, 1440), (0, 0, 1080, 1440)),
            ((1920, 1080), (555, 0, 1365, 1080)),
        ):
            with self.subTest(size=size):
                self.assertEqual(grid_part(*size), part)


if __name__ == "__main__":
    unittest.main()
