import re
import unittest
from pathlib import Path
from unittest import mock

from reelskit.delivery.profiles import QUALITIES, SIZES
from reelskit.delivery.timing import Span
from reelskit.film import layers
from reelskit.motion.overlay import OVERLAYS
from support import film_spec, scene

SIZE, QUALITY = SIZES["720p"], QUALITIES["draft"]


class PictureTests(unittest.TestCase):
    def commands(self, count: int) -> list[list[str]]:
        spans = [Span(10 * index, 10 * index + 10, 30) for index in range(count)]
        with mock.patch.object(layers, "run") as run:
            files = [Path(f"shot-{index}.mp4") for index in range(count)]
            layers.save_pictures(film_spec(), Path(), spans, files, SIZE, QUALITY)
        return [call.args[2] for call in run.call_args_list]

    def test_texts_and_sound_stay_out(self) -> None:
        (command,) = self.commands(2)
        graph = command[command.index("-filter_complex") + 1]
        self.assertNotIn("drawtext", graph)
        self.assertNotIn("aout", graph)
        self.assertIn("trim=start_frame=10:end_frame=20,setpts=PTS-STARTPTS[out1]", graph)

    def test_many_files_are_split_over_several_passes(self) -> None:
        commands = self.commands(layers.FILES_AT_ONCE + 1)
        self.assertEqual([command.count("-map") for command in commands], [layers.FILES_AT_ONCE, 1])


class TextTests(unittest.TestCase):
    def test_both_drawings_have_labels_of_their_own(self) -> None:
        with mock.patch.object(layers, "run") as run:
            layers.save_texts(film_spec(), Path(), Path("titles.mov"), SIZE, QUALITY, OVERLAYS["mov"])
        command = run.call_args.args[2]
        graph = command[command.index("-filter_complex") + 1]
        outputs = [part.rpartition("]")[0].rpartition("[")[2] for part in graph.split(";")]
        self.assertEqual(len(outputs), len(set(outputs)))
        self.assertEqual(re.findall(r"c=(0x\w+)", graph), ["0x000000", "0xFFFFFF"])
        self.assertIn("prores_ks", command)


class TitleFilmTests(unittest.TestCase):
    def test_scene_moves_to_the_start_of_its_own_film(self) -> None:
        texts = [{"text": "First"}, {"text": "Second", "start": 2.5}]
        spec = film_spec(scenes=[{"start": 2, "end": 4, "texts": texts}])
        film, offset = layers.title_film(spec, spec.scenes[0])
        self.assertEqual((offset, film.duration_s), (60, 2))
        self.assertEqual([block.start for block in film.scenes[0].blocks], [0, 0.5])

    def test_every_frame_shows_the_same_texts_as_the_whole_film(self) -> None:
        for start in (0, 1 / 3, 0.51, 1.0334, 2.0001, 7 / 30):
            for fps in (24, 30, 60):
                spec = film_spec(fps=fps, scenes=[scene(start=start, end=start + 1.013)])
                film, offset = layers.title_film(spec, spec.scenes[0])
                moved = [frame + offset for frame in film.scenes[0].frames(fps)]
                with self.subTest(start=start, fps=fps):
                    self.assertEqual(moved, list(spec.scenes[0].frames(fps)))
                    self.assertGreaterEqual(film.scenes[0].start, 0)

    def test_clip_without_texts_needs_no_title(self) -> None:
        clip = {"start": 0, "end": 2, "clip": {"file": "a.mp4"}}
        plain, labelled = film_spec(scenes=[clip, clip | {"text": "Hi"}]).scenes
        self.assertEqual((layers.has_texts(plain), layers.has_texts(labelled)), (False, True))
