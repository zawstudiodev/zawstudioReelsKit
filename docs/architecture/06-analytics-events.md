# 06. Analytics events

Events are a local log of actions in `work/analytics/events.jsonl` (JSON Lines). Nothing is sent anywhere.

## Record format

```json
{"event": "render_finished", "occurred_at": "2026-12-22T10:00:00+00:00", "project": "summer-in-gdansk", "properties": {"folder": "work/projects/summer-in-gdansk", "provider": "ffmpeg", "fps": 30, "size": "1080p", "quality": "standard", "seconds": 42.5}}
```

| Field | Rule |
|---|---|
| `event` | a name from `KNOWN_EVENTS`, in snake_case |
| `project` | project slug |
| `occurred_at` | UTC, ISO 8601 |
| `properties` | flat pairs with text, a number or a boolean |

## Events

| Event | When | Properties besides `folder` |
|---|---|---|
| `project_created` | after `reels init` and `reels copy` | |
| `assets_added` | after `reels assets add`, or a scan that found new files; `project` is empty and there is no `folder` | `count` |
| `captions_saved` | after captions were imported, found in a recording or changed | `count` |
| `check_passed` | after `reels check` without a problem | `warnings`, not with `--all` |
| `check_failed` | after `reels check` with problems | `problems`, `warnings` |
| `sheet_saved` | after `reels frames` saved a review sheet, or `reels review` a page; not the sheets of `reels watch` | `type`: `frames` or `page` |
| `render_started` | before the first frame | see below |
| `render_finished` | after a successful render | `seconds` |
| `render_failed` | after a failed or stopped render | `seconds`, `reason` |
| `cover_saved` | after `reels cover` saved a cover | |
| `loudness_measured` | after `reels loudness` measured a film inside `work/projects/<name>/` | `lufs` |
| `export_finished` | after `reels export` | `platforms`, `ready` |
| `project_approved` | after `reels approve <project>` or `reels status <name> approved` | `note`, when given |
| `project_rejected` | after `reels approve <project> --reject` | `note`, when given |
| `webhook_received` | after a correctly signed webhook | `type` |

A folder without `work/` gets no log for these steps, except for checks and renders.

Older logs can hold other names. They are still shown.

`reels approve <project> --note "ok"` writes the decision of a person into this log and sets the
[status of the project](02-pipeline.md#status-of-a-project) to `approved`, or with `--reject` to `draft`. It publishes and
sends nothing. The note is the one free text in the log, at most 200 characters, so do not put private data in it.
No other event holds texts of the film or paths outside of the folder where `reels` runs.

`reels events --project <name>` shows all events of a project, from the brief (`project_created`) to the approval.

Every `render_started` is followed by `render_finished` or `render_failed`. A start without an end means that the render is still running or that the whole process was killed.

Events of renders and checks have `folder`, the path of the project from the folder where `reels` runs, so that two projects with the same name are not mixed up.
For a project outside of that folder it is only the name of its own folder. [`reels list`](02-pipeline.md#list-of-projects) reads these events. `reels ci` records no checks.

A preview of a range also records `preview`, `from` and `to`. A [transparent overlay](02-pipeline.md#a-transparent-overlay) records `transparent`, and `reels list` leaves it out, because it is not the MP4 film. A render in another [shape](13-render-settings.md#shape) than the one of the project records it as `ratio`.
A render with [other values](02-pipeline.md#parameters) records `with_values`, but not the values, because they can hold a name or a price that is not public yet. A check with other values is not recorded.

`reason` is one of: `stopped by the user`, `missing file`, `no access to a file`, `file error`, `invalid film`, `engine error`, `unexpected error`. The full message appears only in the terminal, because it can hold file paths.

## Privacy

- Keys containing `mail`, `phone`, `token`, `password`, `secret` or `address` are rejected. `ip`, `ipv4` and `ipv6` are rejected as whole words.
- Lists and dictionaries are rejected.
- Records hold no user names or addresses.

## Adding an event

1. Add the name to `KNOWN_EVENTS` in `src/reelskit/integrations/events.py`.
2. Add a row to the table above.
3. Add a test if the event has properties.
