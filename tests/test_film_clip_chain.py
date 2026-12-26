import unittest

from reelskit.film.clip_chain import ClipChain, to_bt709


class ClipChainTests(unittest.TestCase):
    def test_treatments_follow_one_order_however_they_are_given(self) -> None:
        chain = ClipChain(
            fit=["scale=9:16", "crop=9:16"],
            look=["lut3d=warm.cube"],
            stabilize=["vidstabtransform"],
            speed=["minterpolate"],
            frame_rate=["setpts=PTS", "fps=30"],
            colors=["zscale=p=bt709"],
        )
        order = "setpts=PTS,fps=30,zscale=p=bt709,vidstabtransform,minterpolate,lut3d=warm.cube,scale=9:16,crop=9:16"
        self.assertEqual(str(chain), order)

    def test_missing_treatment_leaves_no_filter(self) -> None:
        self.assertEqual(str(ClipChain(["fps=30"])), "fps=30")
        self.assertEqual(str(ClipChain(["fps=30"], fit=["scale=9:16"])), "fps=30,scale=9:16")


class ColorTests(unittest.TestCase):
    def test_hdr_white_and_peak_follow_bt2408(self) -> None:
        filters = to_bt709(is_hdr=True)
        self.assertIn("zscale=t=linear:npl=203", filters)
        self.assertEqual(
            filters[-3:],
            [f"tonemap=mobius:param=0.6:desat=0:peak={1000 / 203:.4f}", "zscale=t=bt709:r=full", "format=gbrp"],
        )

    def test_wide_colors_keep_their_highlights(self) -> None:
        filters = to_bt709(is_hdr=False)
        self.assertIn("zscale=p=bt709", filters)
        self.assertNotIn("tonemap", " ".join(filters))


if __name__ == "__main__":
    unittest.main()
