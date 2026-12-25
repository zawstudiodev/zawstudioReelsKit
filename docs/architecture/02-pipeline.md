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
| `reels render <folder> --keep` | render | also saves the film as `out/<name>-v01.mp4`, `-v02` and so on, see [Earlier versions of a film](#earlier-versions-of-a-film) |
| `reels versions <folder>` | review | lists the saved versions and which files changed since, adds notes with `--note`, and removes old versions after a question |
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

## Earlier versions of a film

A render replaces the last film. With `--keep`, or with `"keep_versions": true` in `data/reel.json`, every finished film also stays under its own number:

```text
out/my-film.mp4        the newest film, as without --keep
out/my-film-v01.mp4    the first saved version
out/my-film-v01.json   how it was made
out/my-film-v02.mp4
out/my-film-v02.json
```

The number is one higher than the highest one in `out/`, also after a change of the project name. A render that fails leaves no version, and two renders at the same time take different numbers.
After the render the command measures the film. When you stop it there, the finished film stays under its number, but without its JSON file it is not in the list of versions.
Versions are always saved in `out/` of the project, also when `--out` sends the usual file somewhere else. The `.gitignore` of this repository covers every `out/` folder, so versions are never committed.

| Render | Saved with `--keep` | Saved with `keep_versions` |
|---|---|---|
| whole film, `standard` or `master` quality | yes | yes |
| whole film, `draft` quality | yes | no, a note says so |
| preview with `--from` or `--to` | refused | no |

The JSON file holds the number, the date with its time zone, the version of the kit, the engine, the frame rate, size and quality, the options of the command, and the SHA-256, length and loudness of the film.
It also holds the state of the project at the start of the render:

- **Project files:** the SHA-256 of every file of the project, except `out/`, hidden files, the `~$` files that Office programs make next to an open document, `__pycache__` and `node_modules`. The files in a linked folder count too, for example recordings on another disk. A link that leads back to one of its own parent folders is not followed.
- **Assets:** the SHA-256 of files outside of the project, such as a shared font, that its JSON, HTML, CSS, JavaScript, SVG and Python files name. A name that a program puts together is not found, and a file outside of the folder where you run `reels` is not recorded.
- **Commit:** only when git tracks the project, with `uncommitted_changes` when the commit alone does not describe it. A project in `work/` has none.

Paths start in the project or in the folder where you run `reels`, so the file has no user name and no folder of your computer. The value of `--out` is left out for the same reason.

A file that another program holds open, or a linked folder whose disk is not connected, does not stop the render. It gets `null` in place of its SHA-256, and one `[WARN]` names it.
Reading 1 GB takes between one and two seconds on a fast disk, so a large linked folder makes `--keep` and `reels versions` slower.

`reels versions work/projects/<slug>` compares these sums with the files as they are now. Run it in the same folder as the render. `--version 1` shows everything about one version.
`not certain` in the table means that no change was found, but some files had no SHA-256 then or have none now. The line below the table says `cannot compare` with their names.

```text
Version  Date              Length  Size    Sources        Note
-------  ----------------  ------  ------  -------------  -----------------------
1        2026-03-02 14:20  30.0 s  9.8 MB  changed since  client liked the ending
2        2026-03-02 16:05  30.0 s  9.6 MB  same as now
Since version 1: changed data/film.json, added film/logo.svg
```

- `--note "client liked the ending"` saves a note with the newest version, or with the one in `--version 1`. An empty note deletes it.
- `--remove 1` removes one version, and `--keep-last 3` removes all but the newest three. The command lists them and asks first. `--yes` skips the question.
- Only films saved by `--keep` or `keep_versions` are removed. A film without its JSON file, or one that another program changed, stays.

The usual file and the newest version are one file on the disk with two names when the file system allows it, and two copies otherwise.
`reels render` never writes into an old file, so it cannot change a version. Another program that edits `out/my-film.mp4` in place changes the newest version too, and `reels versions` then prints `[WARN]`. Edit a copy instead.

## `data/reel.json`

| Field | Required | Rule |
|---|---|---|
| `slug`, `format` | yes | folder name and `9:16` |
| `content` | no | a name from `reels profiles`, default `auto` |
| `platform` | no | `all`, `instagram`, `tiktok` or `youtube`, default `all` |
| `fps` | yes | `auto`, 24, 25, 30, 50 or 60 |
| `resolution` | yes | `auto`, `720p`, `1080p`, `4k` or a matching `[width, height]` |
| `quality` | no | `draft`, `standard` or `master`, default `standard` |
| `keep_versions` | no | `true` saves every whole film in `standard` or `master` quality as a [version](#earlier-versions-of-a-film), default `false` |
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
