import contextlib
import io
import unittest
import warnings
from collections.abc import Sequence

from reelskit.cli import console
from reelskit.sound.cues import Cue, CueWarning, moments, warn, warn_about_late

LEADS = {"riser": 1.5, "whoosh": 0.28}


class CueTests(unittest.TestCase):
    def late(self, cues: Sequence[Cue], duration: float) -> list[str]:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            warn_about_late(cues, duration, lambda name: LEADS.get(name, 0))
        return [str(warning.message) for warning in caught]

    def test_only_a_cue_after_the_last_frame_gives_a_warning(self) -> None:
        cues = (Cue(0, "kick"), Cue(3.999, "bell"), Cue(4, "boom"), Cue(5.25, "zap"))
        self.assertEqual(
            self.late(cues, 4),
            [
                "the cue 'boom' at 4 s comes after the end of the film (4 s)",
                "the cue 'zap' at 5.25 s comes after the end of the film (4 s)",
            ],
        )

    def test_sound_that_ends_with_the_film_gives_no_warning(self) -> None:
        self.assertEqual(self.late((Cue(4, "whoosh"), Cue(4, "riser")), 4), [])

    def test_sound_that_begins_before_the_end_is_heard_in_part(self) -> None:
        late = "comes after the end of the film (4 s)"
        self.assertEqual(
            self.late((Cue(4.2, "whoosh"), Cue(4.28, "whoosh"), Cue(4.3, "whoosh"), Cue(5, "riser")), 4),
            [
                f"the cue 'whoosh' at 4.2 s {late}, only the start of its sound is heard",
                f"the cue 'whoosh' at 4.28 s {late}",
                f"the cue 'whoosh' at 4.3 s {late}",
                f"the cue 'riser' at 5 s {late}, only the start of its sound is heard",
            ],
        )

    def test_times_are_short(self) -> None:
        self.assertEqual(moments([Cue(1.2000000000000002, "bell"), Cue(3, "bell")]), "1.2 s, 3 s")


class WarningTests(unittest.TestCase):
    def test_every_cue_warning_is_a_message_and_others_stay_as_they_are(self) -> None:
        with warnings.catch_warnings(record=True) as others, contextlib.redirect_stderr(io.StringIO()) as errors:
            warnings.simplefilter("always")
            with console.cue_warnings():
                for _ in range(2):
                    warn("no effect has the name 'woosh'")
                warnings.warn("old function", UserWarning, stacklevel=1)
            warn("after the command")
        self.assertEqual(errors.getvalue(), "[WARN] no effect has the name 'woosh'\n" * 2)
        self.assertEqual([warning.category for warning in others], [UserWarning, CueWarning])


if __name__ == "__main__":
    unittest.main()
