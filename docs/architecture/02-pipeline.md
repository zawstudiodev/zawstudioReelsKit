# 02. Pipeline and commands

One reel is one folder in `work/projects/<slug>/`. Commands follow the order of the stages.

```mermaid
flowchart LR
    init --> check --> recommend --> frames --> render --> loudness
    render --> events
    check --> ci
    skills[skills list] --> ci
    assets[assets verify] --> ci
```

| Command | Stage | Purpose |
|---|---|---|
| `reels init <slug> --content brand` | start | creates `brief.md`, `data/reel.json` and the project folders |
| `reels check <folder>` | configuration | checks format, fps, length and margins, and `motion.json` when it exists |
| `reels profiles` | settings | lists the content, size, quality and platform choices |
| `reels recommend <folder>` | settings | recommends fps and size with reasons |
| `reels frames <folder> --at 1 2 3` | review | saves a sheet of frames to `out/frames.png` |
| `reels render <folder>` | render | validates the spec, renders the MP4 to `out/`, checks its size and measures loudness |
| `reels loudness <file>` | sound | measures integrated loudness |
| `reels skills list` | agents | shows the skills and header problems |
| `reels skills sync --agent claude-code` | agents | copies the skills to `.claude/skills/` |
| `reels assets scan` / `verify` | assets | builds and checks the manifest |
| `reels events --last N` | analytics | shows the latest events |
| `reels webhook serve` | integrations | receives webhooks on 127.0.0.1 |
| `reels ci` | quality | runs all CI checks |
| `reels version` | info | shows the version |

## `data/reel.json`

| Field | Required | Rule |
|---|---|---|
| `slug`, `format` | yes | folder name and `9:16` |
| `content` | no | a name from `reels profiles`, default `auto` |
| `platform` | no | `all`, `instagram`, `tiktok` or `youtube`, default `all` |
| `fps` | yes | `auto`, 24, 25, 30, 50 or 60 |
| `resolution` | yes | `auto`, `720p`, `1080p`, `4k` or a matching `[width, height]` |
| `quality` | no | `draft`, `standard` or `master`, default `standard` |
| `duration_s` | yes | from 3 to 180 s |
| `loudness_lufs` | yes | loudness target |
| `elements` | yes | items checked against the margins |

[13-render-settings.md](13-render-settings.md) explains how `auto` is resolved.

## `data/motion.json`

| Field | Required | Rule |
|---|---|---|
| `page` | yes | film page, path from the repository root |
| `duration` | yes | length in seconds |
| `score` | no | Python file with a `compose()` function |
| `fps` | no | 24, 25, 30, 50 or 60, default from `reel.json` or the recommendation |
| `width`, `height` | no | layout of the page, always 1080 and 1920 |
| `samples` | no | shots per frame averaged into motion blur, default from the quality |
| `shutter` | no | fraction of the frame with an open shutter, from 0 to 1 |
| `audio_lufs` | no | default −14 |

When a project has both files, `reels render` uses `motion.json`.

## `data/film.json`

| Field | Required | Rule |
|---|---|---|
| `duration_s` | yes | from 3 to 180 s |
| `fps` | no | as in `motion.json` |
| `size` | yes | layout, exactly `[1080, 1920]` |
| `background` | yes | hex color `#RRGGBB` |
| `font` | yes | relative path to an existing file |
| `scenes` | yes | list of scenes, see below |
| `logo` | no | relative path to an existing file |
| `provider` | no | default `ffmpeg` |
| `audio_lufs` | no | default −14 |

A scene has `start`, `end` and `text`, and optionally `size`, `color`, `y`, `fade_s`, `font`, `boxes` and `logo`.
It must end before the film does, and its text must stay in the safe area between 130 and 950 px. The width is estimated as characters × size × 0.56.
Each line of multi-line text becomes its own filter, because `drawtext` does not wrap lines.

## Events

`render` writes `render_started` and `render_finished` to `work/analytics/events.jsonl`. See [06-analytics-events.md](06-analytics-events.md).
