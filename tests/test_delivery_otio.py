import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reelskit.delivery.otio import AUDIO, Clip, EditTimeline, Marker, Track, document, lanes, save


def at(frame: int, frames: int) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": 25.0, "value": float(frame)},
        "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": 25.0, "value": float(frames)},
    }


class DocumentTests(unittest.TestCase):
    def film(self, *tracks: Track, markers: tuple[Marker, ...] = ()) -> Any:
        return document(EditTimeline("reel", 25, tracks, markers))["tracks"]

    def test_gaps_keep_every_clip_at_its_time(self) -> None:
        clips = (Clip("one", "a.mov", 10, 5, 5), Clip("two", "a.mov", 15, 5, 9), Clip("three", "a.mov", 30, 5, 5))
        items = self.film(Track("Titles", clips))["children"][0]["children"]
        self.assertEqual([item["OTIO_SCHEMA"] for item in items], ["Gap.1", "Clip.2", "Clip.2", "Gap.1", "Clip.2"])
        lengths = [item["source_range"]["duration"]["value"] for item in items]
        self.assertEqual(lengths, [10, 5, 5, 10, 5])

    def test_clip_uses_a_part_of_its_file(self) -> None:
        clip = Clip("Hello", "my captions.mov", 40, 20, 100, source=40)
        item = self.film(Track("Captions", (clip,)))["children"][0]["children"][1]
        self.assertEqual(item["source_range"], at(40, 20))
        media = item["media_references"][item["active_media_reference_key"]]
        self.assertEqual(media["target_url"], "my%20captions.mov")
        self.assertEqual(media["available_range"], at(0, 100))

    def test_tracks_go_from_the_bottom_to_the_top(self) -> None:
        tracks = self.film(Track("Picture", ()), Track("Titles", ()), Track("Sound", (), AUDIO))["children"]
        self.assertEqual(
            [(track["name"], track["kind"]) for track in tracks],
            [("Picture", "Video"), ("Titles", "Video"), ("Sound", "Audio")],
        )

    def test_markers_stand_on_the_whole_film(self) -> None:
        marker = self.film(markers=(Marker("scene 2", 50),))["markers"][0]
        self.assertEqual((marker["name"], marker["color"]), ("scene 2", "GREEN"))
        self.assertEqual(marker["marked_range"], at(50, 1))

    def test_file_is_named_after_the_film(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = save(EditTimeline("żółty", 25, ()), Path(folder))
            self.assertEqual(file.name, "żółty.otio")
            self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["name"], "żółty")


class LaneTests(unittest.TestCase):
    def names(self, *times: tuple[int, int]) -> list[list[str]]:
        clips = [Clip(str(index), "a.mov", start, end - start, 9) for index, (start, end) in enumerate(times)]
        return [[clip.name for clip in lane] for lane in lanes(clips)]

    def test_clips_one_after_another_share_a_track(self) -> None:
        self.assertEqual(self.names((0, 10), (10, 20), (20, 30)), [["0", "1", "2"]])

    def test_overlapping_clip_lies_above_the_earlier_one(self) -> None:
        self.assertEqual(self.names((0, 10), (5, 15), (12, 20)), [["0"], ["1"], ["2"]])

    def test_order_of_painting_wins_over_the_order_of_time(self) -> None:
        self.assertEqual(self.names((10, 20), (0, 5), (0, 12)), [["1", "0"], ["2"]])

    def test_no_clips_need_no_track(self) -> None:
        self.assertEqual(self.names(), [])
