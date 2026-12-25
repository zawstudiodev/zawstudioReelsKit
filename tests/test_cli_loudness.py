import contextlib
import io
import tempfile
import unittest
from unittest import mock

from reelskit.cli.app import main
from reelskit.sound.meter import Moment, NoLoudnessError, SoundLevels

MOMENTS = (Moment(0, -20), Moment(1, -18), Moment(3, -13.3), Moment(6, -15.5), Moment(9, -14.1), Moment(12, -70))
RANGE_HINT = "between the quiet and the loud parts, only a hint in a film under 2 minutes"


class LoudnessReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def report(self, sound: SoundLevels | Exception, *options: str) -> tuple[int, list[str], str]:
        """Return the exit code, the printed lines and the warnings."""
        measured = {"side_effect": [sound]} if isinstance(sound, Exception) else {"return_value": sound}
        with (
            mock.patch("reelskit.cli.loudness.measure", **measured),
            contextlib.redirect_stdout(io.StringIO()) as output,
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            code = main(["loudness", "film.mp4", *options])
        return code, output.getvalue().splitlines(), errors.getvalue()

    def test_every_value_has_its_own_line_with_an_explanation(self) -> None:
        sound = mock.patch(
            "reelskit.cli.loudness.loudest_and_quietest", return_value=([MOMENTS[2], MOMENTS[4]], [MOMENTS[5]])
        )
        with sound:
            code, lines, warnings = self.report(SoundLevels(-14.052, -3.4, 1.31, MOMENTS))
        self.assertEqual((code, warnings), (0, ""))
        self.assertEqual(
            lines,
            [
                "[OK] loudness -14.1 LUFS (target -14): the average of the whole file, also called integrated loudness",
                "[OK] true peak -3.4 dB (limit -1.5): the highest point of the sound wave, also between two samples",
                f"Loudness range: 1.3 LU {RANGE_HINT}",
                "Highest short-term loudness: -13.3 LUFS in the loudest 3 seconds",
                "Loudest moments: 3.0 to 6.0 s (-13.3 LUFS), 9.0 to 12.0 s (-14.1 LUFS)",
                "Quietest moment: 12.0 to 15.0 s (silence)",
            ],
        )

    def test_only_a_peak_above_the_limit_is_a_warning(self) -> None:
        for peak, too_high in ((-1.5, ""), (-1.4, "0.1 dB quieter"), (0.4, "1.9 dB quieter")):
            with self.subTest(peak=peak):
                code, lines, warnings = self.report(SoundLevels(-14, peak, 3, MOMENTS))
                self.assertEqual(code, 0)
                self.assertEqual("[OK] true peak" in "\n".join(lines), not too_high)
                self.assertIn(too_high, warnings)
                self.assertEqual(
                    warnings.count(f"[WARN] true peak {peak} dB is above the limit of -1.5 dB"), bool(too_high)
                )

    def test_only_the_integrated_loudness_decides_about_the_exit_code(self) -> None:
        for integrated, target, code in ((-16, -14, 1), (-16, -16, 0), (-14.96, -14, 0), (-15.04, -14, 1)):
            with self.subTest(integrated=integrated, target=target):
                sound = SoundLevels(integrated, 0, 20, MOMENTS)
                self.assertEqual(self.report(sound, "--target", str(target))[0], code)

    def test_short_sound_says_why_values_are_missing(self) -> None:
        lines = self.report(SoundLevels(-14, -3, None, ()))[1]
        self.assertEqual(len(lines), 3)
        self.assertIn("need at least 3 seconds of sound", lines[-1])
        lines = self.report(SoundLevels(-14, -3, None, (Moment(0, -14),)))[1]
        self.assertIn("Loudness range: not measured, it needs at least 3.4 seconds with sound", lines)
        self.assertIn("Loudest and quietest moments: none, the loudness changes by less than 1 LU", lines)

    def test_missing_quiet_moment_is_explained(self) -> None:
        lines = self.report(SoundLevels(-14, -3, 5, (Moment(0, -14), Moment(0.1, -20))))[1]
        self.assertEqual(lines[-1], "Quietest moment: none, no other 3 seconds are clearly quieter")

    def test_silent_sound_is_a_failed_check(self) -> None:
        reason = "the sound track is silent: film.mp4"
        self.assertEqual(self.report(NoLoudnessError(reason)), (1, [f"[FAIL] {reason}"], ""))


if __name__ == "__main__":
    unittest.main()
