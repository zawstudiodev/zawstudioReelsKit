import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from reelskit.integrations.events import Event, EventLog


class EventTests(unittest.TestCase):
    def test_unknown_event_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Event("unknown", "demo")

    def test_personal_data_keys_are_rejected(self) -> None:
        for key in ("user_email", "client_ip", "home_address", "phone"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Event("render_started", "demo", {key: "x"})

    def test_ip_is_matched_only_as_a_word(self) -> None:
        event = Event("render_started", "demo", {"clip": 1, "script": "a", "description": "b"})
        self.assertEqual(len(event.properties), 3)

    def test_naive_time_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Event("render_started", "demo", occurred_at=datetime(2026, 1, 1))

    def test_log_round_trip(self) -> None:
        log = EventLog(Path(self.enterContext(tempfile.TemporaryDirectory())) / "events.jsonl")
        self.assertEqual(log.read(), [])
        log.append(Event("render_started", "demo", {"provider": "ffmpeg"}))
        record = log.read()[0]
        self.assertEqual((record["event"], record["properties"]), ("render_started", {"provider": "ffmpeg"}))


if __name__ == "__main__":
    unittest.main()
