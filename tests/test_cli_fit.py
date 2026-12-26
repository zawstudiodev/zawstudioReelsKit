import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from typing import Any

from reelskit.cli.codes import identify
from reelskit.cli.fit import show_fit
from reelskit.cli.json_output import print_json
from reelskit.film.fit import Fitted
from reelskit.film.spec import Audio

HAS_SOUND = all(importlib.util.find_spec(name) for name in ("numpy", "scipy"))

if HAS_SOUND:
    from reelskit.sound.fit import Plan


@unittest.skipUnless(HAS_SOUND, "numpy and scipy are not installed")
class MessageTests(unittest.TestCase):
    def shown(self, plan: Any, fit: str = "loop", start_s: float = 0, at: float = 0) -> list[str]:
        music = Fitted("audio", Audio("song.mp3", start_s, fit=fit), at, Path("fitted.wav"), plan)
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(output):
            show_fit([music])
        return output.getvalue().splitlines()

    def test_every_join_is_named_with_its_time_in_the_film(self) -> None:
        for plan, changes, text, code in (
            (
                Plan(0, 21, 16, 8, times=3),
                {},
                "goes back from 16.00 to 8.00 s of the file at 16.0, 24.0 and 32.0 s of the film",
                "fit.joins",
            ),
            (
                Plan(0, 21, 16, 8, times=1),
                {"start_s": 2.5, "at": 4},
                "goes back from 18.50 to 10.50 s of the file at 20.0 s of the film",
                "fit.joins",
            ),
            (
                Plan(0, 5, 4, 2, times=20),
                {},
                "goes back from 4.00 to 2.00 s of the file every 2.0 s from 4.0 to 42.0 s of the film",
                "fit.joins",
            ),
            (
                Plan(1.25, 80, 28, 76, times=1),
                {"fit": "ending"},
                "starts at 1.25 s of the file, jumps ahead from 28.00 to 76.00 s of the file at 26.8 s of the film, "
                "ends together with the film",
                "fit.joins",
            ),
            (
                Plan(2, 20),
                {"fit": "ending"},
                "starts at 2.00 s of the file, ends together with the film",
                "fit.no_joins",
            ),
            (Plan(0, 15), {}, "is long enough, so nothing repeats", "fit.no_joins"),
        ):
            with self.subTest(text):
                (line,) = self.shown(plan, **changes)
                self.assertTrue(line.endswith(f"audio: song.mp3 {text}"), line)
                self.assertEqual(identify(line)[0], code)

    def test_joins_that_can_be_heard_are_a_warning(self) -> None:
        listen = "listen to it at 16.0 s of the film"
        beat = f"song.mp3 has no clear beat, so every join has a longer crossfade of 1.5 s: {listen}"
        other = f"no two places of song.mp3 sound alike, the best differ by 11 dB: {listen}, or choose another track"
        for plan, warnings in (
            (Plan(0, 21, 16, 8, times=1, difference=5.9), []),
            (Plan(0, 21, 16, 8, times=1, steady=False), [beat]),
            (Plan(0, 21, 16, 8, times=1, difference=11.2), [other]),
            (Plan(0, 21, 16, 8, times=1, steady=False, difference=11.2), [beat, other]),
            (Plan(0, 21, steady=False), []),
        ):
            with self.subTest(warnings):
                lines = [line for line in self.shown(plan) if "[WARN]" in line]
                self.assertEqual(lines, [f"[WARN] audio: {warning}" for warning in warnings])
                codes = {beat: "fit.no_beat", other: "fit.different"}
                self.assertEqual(
                    [identify(f"audio: {text}")[0] for text in warnings], [codes[text] for text in warnings]
                )

    def test_json_has_the_exact_seconds_of_every_join(self) -> None:
        music = Fitted("track 2", Audio("song.mp3", 1, fit="ending"), 4, Path("a.wav"), Plan(1.25, 80, 28, 76, times=1))

        def command() -> int:
            show_fit([music])
            return 0

        with contextlib.redirect_stdout(io.StringIO()) as output:
            print_json(command)
        fitted = {"music": "track 2", "file": "song.mp3", "fit": "ending", "from_s": 2.25}
        joins = [{"at_s": 30.75, "leave_s": 29, "enter_s": 77}]
        self.assertEqual(json.loads(output.getvalue())["data"], {"fitted_music": [fitted | {"joins": joins}]})


if __name__ == "__main__":
    unittest.main()
