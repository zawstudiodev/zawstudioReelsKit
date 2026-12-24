# 07. Webhooks

A webhook is an HTTP message sent after an event. The project has a local receiver that verifies signatures.

## Format

- Method: `POST` with `Content-Type: application/json`.
- Header: `X-Reels-Signature: t=<unix-time>,v1=<hex>`.
- Signature: `HMAC-SHA256(secret, "<t>." + body)` in hex.
- Body: JSON with `type` and `data`.

Allowed types: `project.created`, `render.started`, `render.finished`, `asset.updated`.

## Verification

1. Read `t` and `v1` from the header.
2. Check that `|now - t| <= 300` s, which blocks replays.
3. Compute the HMAC of `t.` and the raw body, and compare it in constant time with `hmac.compare_digest`.
4. Parse the JSON only after that.

## Receiver

```powershell
$env:REELS_WEBHOOK_TOKEN = "<random-text-of-16-or-more-characters>"
reels webhook serve --port 8765
```

| Response | Meaning |
|---|---|
| `202` | accepted |
| `400` | invalid JSON, unknown type or invalid `Content-Length` |
| `408` | the whole request did not arrive within 5 s |
| `401` | missing or wrong signature, or a time outside the window |
| `413` | body larger than 64 KiB |

## Security

- The receiver binds only to `127.0.0.1`, `localhost` or `::1` (IPv6), chosen with `--host`, and refuses every other address.
- External access needs a TLS proxy outside this repository.
- The secret never reaches the logs. See [05-access-tokens.md](05-access-tokens.md).
- The 5 s limit starts with the connection and covers the request line, the headers and the body together. Sending byte by byte does not extend it. Other requests are answered in the meantime.
- Every answer closes the connection. The receiver first discards for up to 1 s what the sender still sends, so the answer is not lost when it comes before the end of the body, as with `408` and `413`.

## Signing a message in Python

```python
import time

from reelskit.integrations.webhooks import SIGNATURE_HEADER, sign

secret = b"<secret>"
body = b'{"type": "render.finished", "data": {"project": "demo"}}'
headers = {SIGNATURE_HEADER: sign(secret, body, int(time.time()))}
```
