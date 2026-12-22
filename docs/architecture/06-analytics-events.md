# 06. Analytics events

Events are a local log of actions in `work/analytics/events.jsonl` (JSON Lines). Nothing is sent anywhere.

## Record format

```json
{"event": "render_finished", "occurred_at": "2026-12-22T10:00:00+00:00", "project": "summer-in-gdansk", "properties": {"provider": "ffmpeg", "fps": 30, "size": "1080p", "quality": "standard"}}
```

| Field | Rule |
|---|---|
| `event` | a name from `KNOWN_EVENTS`, in snake_case |
| `project` | project slug |
| `occurred_at` | UTC, ISO 8601 |
| `properties` | flat pairs with text, a number or a boolean |

## Events

| Event | When | Recorded today |
|---|---|---|
| `render_started`, `render_finished` | before and after `reels render` | yes |
| `webhook_received` | after a correctly signed webhook | yes |
| `project_created` | after `reels init` | reserved |
| `check_passed`, `check_failed` | after `reels check` | reserved |
| `loudness_measured` | after a loudness measurement | reserved |
| `publish_requested` | when the user asks to publish; the code itself never publishes | reserved |

## Privacy

- Keys containing `mail`, `phone`, `token`, `password`, `secret` or `address` are rejected. `ip`, `ipv4` and `ipv6` are rejected as whole words.
- Lists and dictionaries are rejected.
- Records hold no user names or addresses.

## Adding an event

1. Add the name to `KNOWN_EVENTS` in `src/reelskit/integrations/events.py`.
2. Add a row to the table above.
3. Add a test if the event has properties.
