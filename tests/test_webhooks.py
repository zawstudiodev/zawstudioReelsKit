import json
import threading
import time
import unittest
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from reelskit.integrations.webhooks import (
    SIGNATURE_HEADER,
    TOLERANCE_S,
    WebhookError,
    make_server,
    parse_event,
    sign,
    verify,
)

SECRET = b"test-secret-0123456789"
BODY = b'{"type": "render.finished", "data": {"project": "demo"}}'
NOW = 1_800_000_000


class SignatureTests(unittest.TestCase):
    def test_signed_body_is_accepted(self) -> None:
        verify(SECRET, BODY, sign(SECRET, BODY, NOW), now=NOW)

    def test_wrong_secret_is_rejected(self) -> None:
        with self.assertRaisesRegex(WebhookError, "does not match"):
            verify(b"other-secret-0123456789", BODY, sign(SECRET, BODY, NOW), now=NOW)

    def test_stale_timestamp_is_rejected(self) -> None:
        with self.assertRaisesRegex(WebhookError, "possible replay"):
            verify(SECRET, BODY, sign(SECRET, BODY, NOW), now=NOW + TOLERANCE_S + 1)

    def test_unknown_event_type_is_rejected(self) -> None:
        with self.assertRaises(WebhookError):
            parse_event(b'{"type": "evil", "data": {}}')


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.received: list[dict[str, Any]] = []
        server = self.enterContext(make_server("127.0.0.1", 0, SECRET, self.received.append))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def post(self, body: bytes, signature: str) -> int:
        try:
            with urlopen(Request(self.url, data=body, headers={SIGNATURE_HEADER: signature})) as response:
                return int(response.status)
        except HTTPError as error:
            error.close()
            return error.code

    def test_valid_event_reaches_the_callback(self) -> None:
        self.assertEqual(self.post(BODY, sign(SECRET, BODY, int(time.time()))), 202)
        self.assertEqual(self.received, [json.loads(BODY)])

    def test_errors_use_the_right_http_status(self) -> None:
        self.assertEqual(self.post(BODY, ""), 401)
        self.assertEqual(self.post(b"{", sign(SECRET, b"{", int(time.time()))), 400)
        self.assertEqual(self.received, [])

    def test_public_bind_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            make_server("0.0.0.0", 0, SECRET, self.received.append)


if __name__ == "__main__":
    unittest.main()
