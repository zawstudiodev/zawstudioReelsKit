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
| `reels doctor` | start | checks Python, ffmpeg, the motion packages, Chromium and write access, and names the ready engines |
| `reels init <slug> --content brand` | start | creates `brief.md`, the project folders and a sample film (`film/`, `data/motion.json`) that renders at once, with its length in `data/reel.json` |
| `reels check <folder>` | configuration | checks format, fps, length and margins, and `motion.json` and `film.json` when they exist; warns when there is no film file or one of the two is not used |
| `reels profiles` | settings | lists the content, size, quality and platform choices |
| `reels recommend <folder>` | settings | recommends fps and size with reasons |
| `reels captions <folder> file.srt` | captions | imports an SRT file to `data/captions.json` and checks its timing; without a file it checks the saved captions |
| `reels beats <folder>` | rhythm | finds the tempo and the beats of the music and saves them to `data/beats.json`; `--snap` moves the scene changes of `film.json` to beats |
| `reels frames <folder> --at 1 2 3` | review | saves a sheet of frames of a film with `motion.json` to `out/frames.png`; `--zones` shades what the platform covers |
| `reels render <folder>` | render | validates the spec, renders the MP4 to `out/`, checks its size and measures loudness |
| `reels render <folder> --from 4 --to 8` | review | renders one range with its sound to `out/<name>.preview.mp4` and never replaces the full render |
| `reels cover <folder> --at 2.5 --grid` | publishing | saves a PNG or JPEG cover at the output size, and the part that a 3:4 profile grid shows |
| `reels loudness <file>` | sound | measures integrated loudness |
| `reels skills list` | agents | shows the skills and header problems |
| `reels skills sync --agent claude-code` | agents | copies the skills to `.claude/skills/` |
| `reels assets scan` / `verify` | assets | builds and checks the manifest |
| `reels events --last N` | analytics | shows the latest events |
| `reels webhook serve` | integrations | receives webhooks on 127.0.0.1 |
| `reels ci` | quality | runs all CI checks |
| `reels version` | info | shows the version |

All JSON files are UTF-8. A BOM, the hidden mark that Windows PowerShell 5.1 and some editors put at the start of a file,
is accepted in the files below and in `manifest.json`. The kit saves its files without it.
In PowerShell 5.1 use `Set-Content -Encoding utf8`, because `>` saves UTF-16, which every command refuses.

`--out` saves the result somewhere else: `render` needs a name that ends with `.mp4`, `frames` one that ends with `.png`, and `cover` one that ends with `.png`, `.jpg` or `.jpeg`.
Another name or a folder stops the command before any work starts.

`reels render` writes the new film to a hidden file next to the old one, for example `.my-film-1a2b3c4d.mp4`, and replaces the old film only when the new one is complete.
After an error or Ctrl+C the hidden file is removed and the old film stays as it was, also with `--out`. A program that is ended by force or a power cut can leave the hidden file behind, and you can delete it.
A write-protected film is refused before the render starts. The same happens on Windows when another program has the film open, but some players allow the render to start, and then the command reports the open film at the end and keeps it.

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
| `elements` | yes | items with `name`, `x` and `width`, checked against the 130 px margins; with `y` and `height` also against the [covered zones](13-render-settings.md#covered-zones) |
| `lines` | no | list of texts, a note for you and your agent; no command reads it |
| `loudness_lufs` | no | a number that older versions wrote; no command reads it |

`reels check` refuses unknown fields and wrong types. For a typing error it names the closest field, also in the other files below:

```text
[FAIL] reel.json: unknown field platfrom, did you mean platform?
```

The loudness target of a film is `audio_lufs` in `motion.json` or `film.json`.

[13-render-settings.md](13-render-settings.md) explains how `auto` is resolved.

## `data/motion.json`

| Field | Required | Rule |
|---|---|---|
| `page` | yes | film page, path from the folder where you run `reels`; `reels init` writes it |
| `duration` | yes | length of the film, from 3 to 180 s |
| `score` | no | Python file with a `compose()` function that returns 48 kHz sound as a NumPy array of shape `(samples,)` or `(samples, 1)` for mono, or `(samples, 2)` for stereo |
| `fps` | no | 24, 25, 30, 50 or 60, default from `reel.json` or the recommendation |
| `width`, `height` | no | layout of the page, always 1080 and 1920 |
| `samples` | no | shots per frame averaged into motion blur, default from the quality |
| `shutter` | no | fraction of the frame with an open shutter, from 0 to 1 |
| `audio_lufs` | no | from −70 to −5, default −14 |

When a project has both files, `reels render` uses `motion.json`. `reels cover` and `reels frames` do the same.
A new project has it, so delete `data/motion.json` to make a film from `film.json`.

These three commands check the project before they draw: `reel.json`, the rules of the film file, and every file that it names.
`reels frames` needs `motion.json`. For a project with only `film.json` it stops and names the commands to use instead.

## `data/film.json`

| Field | Required | Rule |
|---|---|---|
| `duration_s` | yes | from 3 to 180 s |
| `fps` | no | as in `motion.json` |
| `size` | yes | layout, exactly `[1080, 1920]` |
| `background` | yes | hex color `#RRGGBB` |
| `font` | yes | relative path to an existing file that has every character of the text |
| `scenes` | yes | list of at least one scene, see below |
| `logo` | no | relative path to a picture, best a PNG; an animation shows its first frame |
| `provider` | no | default `ffmpeg` |
| `audio_lufs` | no | from −70 to −5, default −14 |
| `audio` | no | your own music or voice, see below; without it the film gets a plain tone |
| `composition` | no | path to the `index.html` of a HyperFrames project, see [03-providers.md](03-providers.md#hyperframes-optional-tested) |

`reels check` refuses a scene with a value outside these ranges:

| Field | Default | Range |
|---|---|---|
| `start` | | 0 or more, lower than `end` |
| `end` | | at most `duration_s` |
| `text` | | not empty |
| `size` | 96 | from 16 to 1464 px: smaller text cannot be read on a phone, and a single larger letter does not fit between the margins |
| `color` | `#FFFFFF` | `#RRGGBB` |
| `y` | 860 | top of the text, from 0 to 1920 px minus its height, which is lines × `size` × 1.2 |
| `fade_s` | 0.4 | from 0 to the length of the scene; the default also works in a shorter scene |
| `font` | `font` of the film | relative path to an existing file |
| `boxes` | none | `x`, `y`, `w`, `h` and `color`; `w` and `h` above 0, the whole box in the frame |
| `logo` | none | `x`, `y` and `w`, inside the frame |

A scene has `start`, `end` and `text`, and optionally `size`, `color`, `y`, `fade_s`, `font`, `boxes` and `logo`.
It is on screen from `start` up to, but not including, `end`, so the next scene can start at the same second.
Its text fades in from transparent within `fade_s` seconds, default 0.4, so save a cover after the fade. With `fade_s: 0` the text is fully visible from the first frame.
It must end before the film does, and its text must stay in the safe area between 130 and 950 px. The width is estimated as characters × size × 0.56.
Each line of multi-line text becomes its own filter, because `drawtext` does not wrap lines.

`drawtext` draws an empty box for a character that the font does not have. `reels check`, `reels render` and `reels cover` therefore stop with `[FAIL]` and
name the scene, the font and the missing characters. Characters that draw nothing, such as joiners and line breaks, are not reported.
The check reads TrueType and OpenType files, and the first font of a `.ttc` file. `reels check` prints `[WARN]` for a font that it cannot read.
It looks at single characters, so it does not find Arabic letters whose joined forms are missing in the font.

The whole box of a logo must be inside the frame. `w` is its width, at least 1 px, and the height follows from the size of the picture.
`reels check` reads that size from PNG, JPEG and WebP files. For another format, such as BMP or TIFF, it checks everything except the height.

`reels check` prints `[WARN]` with both scene numbers and the shared time when the texts of two scenes overlap.
That means that the scenes share time and a line of one crosses a line of the other. A line counts as `size` high, and its width does not matter, because every line is centred.
Scenes that only follow each other, texts at different heights and empty lines give no warning. A box that hides the text of another scene is not taken into account.

### Your own music or voice

```json
{
  "audio": {
    "file": "work/assets/music/theme.mp3",
    "start_s": 12.5,
    "volume": 1,
    "fade_in_s": 0.5,
    "fade_out_s": 1.5
  }
}
```

| Field | Rule |
|---|---|
| `file` | WAV, MP3 or another file that ffmpeg reads, path from the repository root |
| `start_s` | the second of the track at which the film starts, default 0 |
| `volume` | above 0, at most 1; applied after `audio_lufs`, so 0.5 makes the film 6 dB quieter on purpose |
| `fade_in_s`, `fade_out_s` | length of the fades, default 0 |

The track is cut to the film, measured, and brought to `audio_lufs` with one constant gain when its peaks allow it. A shorter track ends in silence.
`reels check` reports a missing file and prints `[WARN]` when the track has no license in the nearest `manifest.json`.

## One film length

The length of a film is written in up to three places. The render uses `motion.json` or `film.json`, and the others must agree with it.

| Place | Field | Compared by |
|---|---|---|
| `data/reel.json` | `duration_s` | `reels check` and `reels render` |
| `data/motion.json` or `data/film.json` | `duration` or `duration_s` | `reels check` and `reels render` |
| page of an animated film | `duration` in `createFilm` | `reels render` |

A difference above one frame gives a `[WARN]` with every place and its value. The command continues.

- **Page:** only a browser can run the page, and `reels check` works without one. It does not guess the length from the source.
  `reels render` asks the page once, before the first frame is drawn. `reels render <folder> --from 0 --to 0.1 --quality draft` is the quickest way to compare all three places.
- **One frame** follows the frame rate of the render. `reels check` reads `fps` from `motion.json` or `film.json`, then from `reel.json`.
  With `auto` it counts with 24 fps, the lowest rate with the longest frame, so it never warns about a difference that the render accepts.
- When a project has both `motion.json` and `film.json`, only `motion.json` is compared.
- A HyperFrames composition is not compared here. Its render reports a composition that is [too short](03-providers.md#hyperframes-optional-tested).

## `data/beats.json`

`reels beats <folder>` listens to the music of the film, prints the tempo and saves the beats:

```json
{ "file": "work/assets/music/theme.mp3", "bpm": 120.0, "beats": [0.5, 1.0, 1.5, 2.0, 2.5], "bars": [0.5, 2.5], "start_s": 0 }
```

`beats` are seconds of the film, so `start_s` of the track is already counted in. `bars` are the first beats of the bars.
`start_s` only says from which second of the track the beats were counted. A file that you write by hand may leave it out.
The music is `audio` in `film.json`, or `score` in `motion.json`. For other music name a sound or film file, which counts from its own start: `reels beats <folder> song.mp3`.
The command needs the motion packages (`python -m pip install -e ".[motion]"`), also for a text film. Run it again after you change the track or `start_s`.
`--beats` and `--snap` print `[WARN]` when `film.json` names another file or another `start_s` than `data/beats.json`.

- **Confidence** runs from 0 to 1 and says how well the sound repeats from beat to beat. Below 0.35 the command stops, saves nothing and says why,
  for example for speech, noise, silence or less than 5 s of sound. Music under a voice is usually refused too, so name the file with the music alone.
- **Tempo** must be steady. A track below about 80 BPM can come out at double its tempo, and one from about 150 BPM at half.
  The beats still fit the music, but there are twice or half as many as you count.
- **Bars are a guess.** The command counts four beats and starts at the beat with the strongest bass. This is often wrong for music with the same kick on every beat.
  `--first-bar 1.5` names a second of the film in which a bar starts, and `--beats-per-bar 3` changes the count.
- **A short track** does not repeat in the film. The command prints `[WARN]` with the length of the silence. A long track is used up to the end of the film.

### Scene changes on the beat

`reels check <folder> --beats` shows how far each scene change of `film.json` is from the nearest beat, in milliseconds and frames.
`reels beats <folder> --snap` shows how to move them, and `--yes` writes the plan:

```text
second  new second  change                        plan
1.900   1.700       scene 1 ends, scene 2 starts  moves -200 ms (-6 frames)
4.100   4.200       scene 2 ends, scene 3 starts  moves +100 ms (+3 frames)
```

`--snap` belongs to `reels beats`, because `reels check` only reads and never changes a file.

- A change moves to the nearest beat, at most 0.25 s away. `--limit 0.1` sets another limit. The new time is the frame closest to the beat, at the frame rate of the project.
- A change stays where it is, with the reason, when a scene would get too short for its text (20 characters per second, 17 for Polish), when the order would change, or when no beat is close.
- The start and the end of the film never move, so its length stays the same.
- Only the numbers that move are replaced. The old file stays next to the new one as `film.json.bak1`, then `film.json.bak2`.
- Each change moves on its own, so a short overlap or gap between two scenes can get longer or shorter. The plan shows both changes.
- A voice in the track does not move with the scenes. Look at the plan and listen to the film before you publish it.
- A scene starts to fade in on the beat. For a hard cut set its `fade_s` to 0.

`--snap` uses the saved `data/beats.json`, so you can correct the file by hand first. `reels beats` without `--snap` replaces it.

An animated film has its scenes in the page, not in a JSON file, so `--snap` and `--beats` do not work there. `film.js` can read the beats instead,
and `score.py` can read them with `json`:

```js
import { pulse } from 'motion';

const { beats } = await fetch('../data/beats.json').then((response) => response.json());
const hit = (t) => Math.max(...beats.map((beat) => pulse(t, beat)));
```

`hit(t)` is 1 on a beat and falls to 0 after it, for example for the size of a logo.

### Stronger beat models

The built-in detector is a small NumPy program. A trained model can follow a changing tempo and hear where bars start. The kit does not install or download one.
You can run it yourself and write its times, minus `start_s`, to `data/beats.json`. Check the license first (read on 2026-12-25):

| Model | License of the code | License of the trained model | Films for clients and ads |
|---|---|---|---|
| [Beat This!](https://github.com/CPJKU/beat_this#license) | MIT | MIT | allowed; the authors note that some training files are copyrighted and leave it to you to assess what this means for your use |
| [madmom](https://github.com/CPJKU/madmom/blob/main/LICENSE) | BSD | CC BY-NC-SA 4.0 | **not allowed** without an agreement with the authors, because the model is only for non-commercial use |

## `data/captions.json`

`reels captions <folder> file.srt` creates it from an SRT file in UTF-8, UTF-16 or Windows-1250. Styling tags are removed.

```json
{ "captions": [{ "start": 0.5, "end": 2, "text": "First words" }] }
```

| Problem | Result |
|---|---|
| captions overlap, end before they start or after the film | `[FAIL]`, nothing is imported |
| a caption without text, or one in `captions.json` that starts before 0 | `[FAIL]` |
| text without a time, an unreadable time, a missing empty line | `[FAIL]`, nothing is imported |
| more than 20 characters per second, 17 when the text has Polish letters | `[WARN]`, the import continues |
| characters that the fonts of the film do not have | `[WARN]`, the import continues |

Captions of up to three words that follow each other count as one sentence, because people read them together.
The limits come from the Netflix guides for [English](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide)
and [Polish](https://partnerhelp.netflixstudios.com/hc/en-us/articles/216787928-Polish-Timed-Text-Style-Guide), checked on 2026-12-22.

The characters are compared with the TrueType and OpenType files in the `@font-face` rules of the film page and its stylesheets, or with the main `font`
of `film.json`. A character is reported when none of these files has it. It is only a warning, because the browser draws the character with another font,
which looks different and depends on the computer. Nothing is compared when the page has no such rule, when a stylesheet or a font comes from another
server, or when a font file is missing or has another format such as WOFF2. The check does not know which of the fonts `.caption` uses, and does not see
fonts loaded by JavaScript or `@import`, or other texts of the page.

A film page shows the captions with one helper:

```js
import { captions, createFilm } from 'motion';

const file = await fetch('../data/captions.json').then((response) => response.json());
const show = captions(document.getElementById('stage'), file.captions);
createFilm({ duration, scenes, always: show, ready: document.fonts.ready });
```

Each caption is a `p.caption` with a `span.word` for every word. A word gets the class `spoken` when its turn comes.
SRT holds one time per caption, so the turns inside a caption follow the length of the words. Use one word per caption for exact highlights.

## Events

`render` writes `render_started` and `render_finished` to `work/analytics/events.jsonl`. See [06-analytics-events.md](06-analytics-events.md).
