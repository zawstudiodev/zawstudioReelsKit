import unittest

from reelskit.cli.codes import identify
from reelskit.motion.caption_places import problems


class CaptionPlacesTests(unittest.TestCase):
    def test_every_blocked_part_has_a_message_with_its_time(self) -> None:
        self.assertEqual(problems([]), [])
        messages = problems([(1.33, 2.66), (4, 6)])
        self.assertIn("no free place from 1.33 s to 2.66 s", messages[0])
        self.assertIn("from 4 s to 6 s", messages[1])
        self.assertEqual({identify(message)[0] for message in messages}, {"captions.no_place"})
