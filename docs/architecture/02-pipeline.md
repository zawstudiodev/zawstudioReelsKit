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
| `reels frames <folder> --at 1 2 3` | review | saves a sheet of frames of a film with `motion.json` to `out/frames.png`; `--zones` shades what the platform covers |
| `reels render <folder>` | render | validates the spec, renders the MP4 to `out/`, checks its size and measures loudness |
| `reels render <folder> --from 4 --to 8` | review | renders one range with its sound to `out/<name>.preview.mp4` and never replaces the full render |
| `reels cover <folder> --at 2.5 --grid` | publishing | saves a PNG or JPEG cover at the output size, and the part that a 3:4 profile grid shows |
| `reels loop <file or folder>` | review | checks if a film [loops smoothly](#a-film-that-loops) and saves a preview of the join to `<film>.loop.mp4` |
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
| `loop` | no | `true` checks after each full render if the film [loops smoothly](#a-film-that-loops), default `false` |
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

## A film that loops

When a film is repeated, its first frame follows the last one. `reels loop` checks how this join looks and sounds:

```text
[WARN] loop of my-film.mp4, picture: clear jump, sound: jump in loudness
[OK] saved the end and the start of the film as a preview: work/projects/my-film/out/my-film.loop.mp4
```

The command takes a film, or a project folder with a rendered film. The preview plays the last two seconds and then the first two, so the join is in the middle.
A film shorter than two seconds plays there twice. `--out` saves the preview to another `.mp4` file.
The preview of `my-film.mov` is `my-film.mov.loop.mp4`, so it never takes the place of the preview of `my-film.mp4`.
The command replaces only its own earlier preview. When you have another film with that name, it stops and changes nothing.
A preview with this name is not material, so `reels assets` and `reels recommend` leave it out.
A film does not have to loop, so a jump is a note and not an error: the exit code is 0.

With `"loop": true` in `data/reel.json`, `reels render` does the same after each full render. Without this field it does not mention the loop.
A check or a preview that fails there gives only a warning, because the film is ready.

**Picture.** The change between two frames is the average difference of their pixels in brightness and color, measured on a copy that is 180 px wide.
Differences of up to 4 of the 255 levels do not count, because compression alone changes a still picture that much. So you can already check a draft.
The change at the join is compared with the usual change near it, which is the third largest one in the two seconds on each side.
So a fast film may change more at the join than a calm one, and motion in equal steps is not a jump. A usual change below 0.015% counts as 0.015%.

| Result | Change at the join | Measured films |
|---|---|---|
| `smooth` | up to 2 times the usual one | sample film of the template 0.4; drafts with a calm title on a photo up to 1.4; a disc that swings across the frame 0.7, without its last frame 1.4 |
| `small jump` | up to 5 times | the disc without its last 2 frames 2.2, without 3 frames 3.0, without 5 frames 4.6 |
| `clear jump` | more | the disc without its last 10 frames 8.7; the text example 6.2; the animated example 19 |

**Sound.** The sound of the finished film is decoded and cut to the exact length of the picture. An AAC encoder adds silent samples at both ends to fill its packets
([Apple](https://developer.apple.com/documentation/quicktime-file-format/background_aac_encoding), checked on 2026-12-25). They are not part of the film and are not reported.
In a WebM or TS file the sound can start a little before the picture. The check starts both at the first frame.

| Result | Meaning |
|---|---|
| `click at the join` | The step from the last sample to the first one is more than 5 times the largest step within 20 ms on each side, and above 2.5% of full scale. At the bit rates of the kit it was at most 4.6 times in 80 loops of whole tones. Of 80 loops with tones cut at a random place 49 were reported, because the others ended close to the value of the start. |
| `jump in loudness` | The level changes between the last and the first 0.4 s by more than 6 dB, and by more than 1.5 times the largest change in the same direction inside the film. A beat that gets louder before every hit passes. |
| `smooth` | neither of them; silence on both sides is smooth |
| `none` | the film has no sound |

The check compares numbers, so watch the preview too. These cases it does not judge well:

- Motion that turns around at the join is `smooth`, because the picture changes there as much as before.
- Three or more cuts near the join make a cut usual, so one more cut at the join is `smooth`.
- A whole picture that gets only a little darker, for example by 3%, is `smooth`.
- Strong film grain can hide a jump or look like one.
- A beat that comes too early is not heard.
- A film with a variable frame rate, for example from a phone, is checked and shown at its average rate. Its sound can get a false `click at the join`, and so can AAC sound in an MKV file.

For a loop, let every movement and every tone end after whole periods, for example `Math.sin(2 * Math.PI * t / DURATION)`.
`mix.master` starts its filters in silence, and notes ring past the end of the film. Write three rounds of the sound, master them together and return the middle one:

```python
def compose():
    track = mix.Bus(3 * 4.0)
    for beat in range(3 * 8):
        track.add(synth.kick(), beat * 0.5)
    rounds = mix.master(track.data)
    return rounds[len(rounds) // 3 : 2 * len(rounds) // 3]
```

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
