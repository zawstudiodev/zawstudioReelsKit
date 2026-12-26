import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit import standards
from reelskit.film.clip_look import MIDDLE, Correction, Look, look_at, look_problems, lut_problems
from support import cube_file, touch

CLIP = "work/assets/video/clip.mp4"
LUT = "work/assets/luts/warm.cube"


class CorrectionTests(unittest.TestCase):
    def curves(self, **changes: float) -> list[str]:
        """Return the curves of red, green and blue."""
        return Correction(CLIP, **changes).filter().removeprefix("lutrgb=").removesuffix("'").split("':")

    def test_every_value_changes_only_its_own_colors(self) -> None:
        plain = "'maxval*(1.000000*pow(val/maxval,1.000000))"
        self.assertEqual(self.curves(), [f"r={plain}", f"g={plain}", f"b={plain}"])
        self.assertEqual(self.curves(red=0.5)[1:], [f"g={plain}", f"b={plain}"])
        self.assertEqual(self.curves(blue=0.5)[:2], [f"r={plain}", f"g={plain}"])
        self.assertEqual(self.curves(exposure=-1), [f"{name}={self.half}" for name in "rgb"])
        self.assertEqual(self.curves(red=0.5)[0], f"r={self.half}")

    @property
    def half(self) -> str:
        return f"'maxval*({0.5 ** (1 / 2.2):.6f}*pow(val/maxval,1.000000))"

    def test_contrast_turns_around_middle_gray(self) -> None:
        for contrast in (0.5, 0.8, 1.7):
            with self.subTest(contrast=contrast):
                factor = float(self.curves(contrast=contrast)[0].partition("*pow")[0].rpartition("(")[2].split(",")[-1])
                self.assertAlmostEqual(factor * MIDDLE**contrast, MIDDLE, places=5)
        self.assertAlmostEqual(MIDDLE, 0.4587, places=4)

    def test_only_a_curve_above_full_light_bends(self) -> None:
        for changes, bent in (
            ({"exposure": 0.1}, [True] * 3),
            ({"exposure": -1.5}, [False] * 3),
            ({"red": 1.2, "blue": 0.8}, [True, False, False]),
            ({"contrast": 1.2}, [True] * 3),
            ({"contrast": 0.8}, [False] * 3),
        ):
            with self.subTest(changes=changes):
                self.assertEqual(["if(gt(ld(1),0)" in curve for curve in self.curves(**changes)], bent)

    def test_values_that_would_destroy_the_picture_are_refused(self) -> None:
        for name, value, limits in (
            ("exposure", 3.1, "exposure must be from -3 to 3 stops"),
            ("exposure", -3.1, "exposure must be from -3 to 3 stops"),
            ("contrast", 0, "contrast must be from 0.5 to 2, and 1 changes nothing"),
            ("contrast", 2.1, "contrast must be from 0.5 to 2, and 1 changes nothing"),
            ("red", 0.2, "red must be from 0.25 to 4, and 1 changes nothing"),
            ("blue", 4.1, "blue must be from 0.25 to 4, and 1 changes nothing"),
        ):
            with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, f"^{limits}$"):
                Correction(CLIP, **{name: value})
        Correction(CLIP, 3, 0.5, 4, 0.25)
        Correction(CLIP, -3, 2, 0.25, 4)

    def test_scale_and_limits_are_the_documented_ones(self) -> None:
        self.assertEqual((standards.DISPLAY_GAMMA, standards.MIDDLE_GRAY, standards.HIGHLIGHT_START), (2.2, 0.18, 0.8))
        limits = standards.MAX_EXPOSURE_STOPS, standards.MAX_CONTRAST, standards.MAX_COLOR_GAIN
        self.assertEqual(limits, (3, 2, 4))


class LookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        touch(self.root / CLIP)
        cube_file(self.root / LUT)

    def test_clip_without_a_look_gets_no_filter_and_no_file(self) -> None:
        self.assertEqual(Look().steps("clip0.cube", "bt709"), ())
        Look(Correction(CLIP)).save(self.root / "clip0.cube")
        self.assertFalse((self.root / "clip0.cube").exists())

    def test_correction_comes_before_the_lut(self) -> None:
        correction = Correction(CLIP, 0.5)
        steps = Look(correction, self.root / LUT).steps("clip0.cube")
        self.assertEqual(steps[1:], ["format=gbrp16le", correction.filter(), "lut3d=clip0.cube:interp=tetrahedral"])
        self.assertEqual([len(Look(*look).steps("a")) for look in ((correction,), (None, self.root / LUT))], [3, 3])

    def test_colors_that_a_file_does_not_name_are_given(self) -> None:
        look = Look(Correction(CLIP))
        self.assertIn("scale=in_color_matrix=bt709:flags=", look.steps("a", "bt709")[0])
        self.assertNotIn("matrix", look.steps("a")[0])

    def test_saved_lut_is_a_clean_copy(self) -> None:
        copy = self.root / "clip0.cube"
        Look(lut=self.root / LUT).save(copy)
        self.assertEqual(copy.read_text(encoding="ascii").splitlines()[0], "LUT_3D_SIZE 2")

    def test_correction_belongs_to_the_file_however_its_path_is_written(self) -> None:
        file = (self.root / CLIP).resolve()
        for name in (CLIP, "work/projects/../assets/video/clip.mp4", file.as_posix()):
            with self.subTest(name=name):
                correction = Correction(name, 1)
                self.assertEqual(look_at(file, self.root, [Correction("b.mp4"), correction], None), Look(correction))
        self.assertEqual(look_at(file, self.root, [Correction("clip.mp4")], ""), Look())
        self.assertEqual(look_at(file, self.root, [], LUT), Look(None, self.root / LUT))

    def problems(self, *corrections: dict[str, Any], lut: str | None = None) -> list[str]:
        return look_problems(self.root, [Correction(**item) for item in corrections], lut)

    def test_missing_and_repeated_files_are_named(self) -> None:
        self.assertEqual(self.problems({"file": CLIP}, lut=LUT), [])
        self.assertEqual(self.problems(lut=""), [])
        found = self.problems({"file": "a.mp4"}, {"file": CLIP}, {"file": CLIP}, lut="none.cube")
        self.assertEqual(
            found,
            [
                f"corrections: {CLIP} is there 2 times, keep one",
                "corrections: missing file a.mp4",
                "missing LUT file: none.cube (put it in work/assets/luts)",
            ],
        )

    def test_damaged_lut_is_a_problem(self) -> None:
        touch(self.root / LUT, b"LUT_1D_SIZE 2")
        (problem,) = lut_problems(self.root, LUT)
        self.assertIn("cannot use the LUT warm.cube: a 1D table", problem)


if __name__ == "__main__":
    unittest.main()
