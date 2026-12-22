import unittest

from reelskit.sound.loudness import parse_loudnorm_output, within_target

FFMPEG_OUTPUT = """
[Parsed_loudnorm_0 @ 0x1]
{
    "input_i" : "-14.32",
    "input_tp" : "-3.10",
    "input_lra" : "4.00"
}
"""


class LoudnessTests(unittest.TestCase):
    def test_integrated_loudness_is_parsed(self) -> None:
        self.assertAlmostEqual(parse_loudnorm_output(FFMPEG_OUTPUT), -14.32)

    def test_output_without_a_result_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_loudnorm_output("no data")

    def test_tolerance(self) -> None:
        self.assertTrue(within_target(-14.5))
        self.assertFalse(within_target(-17.0))


if __name__ == "__main__":
    unittest.main()
