# 08. Terminal UI and UX

The interface is the terminal, because the agent and the human work in the same place. The helpers are in `src/reelskit/cli/console.py`.

## Rules

1. **Text labels:** `[OK]`, `[FAIL]` and `[WARN]`. No emoji, because a Windows console may not show them.
   A warning asks a person to look at something and does not change the exit code.
2. **One message per line.** The result first, then the detail.
3. **An error says what to do.** A missing token names the variable to set.
4. **Failures and warnings go to standard error**, except for summaries such as `reels ci`.
5. **Text by default, JSON on request.** Every command accepts `--json` and then prints one [JSON object](#json-output) with stable message codes.
   Without the option only `reels events` prints for programs, one JSON object per line.
6. **Exit codes:** `0` success, `1` a check failed, `2` wrong usage or a missing program, `130` stopped with Ctrl+C.
7. **Plain English** without jargon.

## Tables

`console.table(headers, rows)` aligns columns to the widest cell.

```text
Skill          Description
-------------  ------------------------------------------
reel-brief     Collects the brief before a reel is written
reel-loudness  Measures the loudness of a finished file
```

## Sample output

```text
[OK] configuration and margins are valid
[FAIL] scene 2: right edge at 980 px, maximum is 950 px
```

## JSON output

`--json` works with every command, before or after its name. The command then prints one JSON object instead of text:

```sh
reels check work/projects/my-film --json
```

```json
{
  "ok": false,
  "messages": [
    {
      "level": "fail",
      "code": "margin.right",
      "text": "title: right edge at 980 px, maximum is 950 px"
    }
  ],
  "files": [],
  "data": {
    "project": "work/projects/my-film",
    "problems": 1,
    "warnings": 0,
    "film_file": "work/projects/my-film/data/motion.json",
    "reel": {
      "content": "auto",
      "platform": "all",
      "fps": "auto",
      "resolution": "auto",
      "quality": "standard",
      "duration_s": 4
    },
    "safe_area": {
      "left": 130,
      "right": 950,
      "top": 288,
      "bottom": 1248
    }
  }
}
```

| Key | Contents |
|---|---|
| `ok` | `true` when the exit code is `0` |
| `messages` | everything that the command says, in order: a `level` (`ok`, `warn`, `fail`, `note`), a `code` and the `text` |
| `files` | paths that the command wrote |
| `data` | values of the command, see the table below; `_s`, `_mb` and `_lufs` at the end of a name are units, and `null` means that there is no value |

- Compare the `code`, never the `text`. A text can be improved in any release, a code stays the same. It also does not depend on a
  caption, a name or an error of another program inside the text.
- The exit codes are the same as without the option. The object is also printed for a wrong argument, an error and Ctrl+C.
- The object comes at the end of the command. `reels webhook serve --json` prints it when the receiver stops.
- Standard output holds nothing but the object, and failures and warnings are in it too. What other programs print, for example a tool
  that `score.py` starts, goes to standard error, together with the traceback of an unexpected error.
- Characters outside ASCII are escaped (`\u017c`), so the object is read correctly in every terminal. Windows paths keep their backslashes.

| Command | `data` |
|---|---|
| `check` | `project`, number of `problems` and `warnings`, `film_file`, `reel` with the values from `reel.json`, and `safe_area` with the edges in layout pixels |
| `recommend` | `recommended` with `fps`, `size`, `width`, `height` and a reason for both, and `settings` with what a render would use |
| `render` | `project`, `film_file`, `settings`, `engine`, `preview` with `from_s` and `to_s`; for a whole film also `file_size_mb`, `max_file_size_mb`, `loudness_lufs` and `target_lufs` |
| `loudness` | `file`, `loudness_lufs`, `target_lufs` |
| `doctor`, `ci` | `checks` with `name`, `ok` and `message`; `doctor` also `ready_engines` |
| `events` | `events`, the same objects that the command prints as JSON Lines without the option |
| `profiles`, `skills list` | their tables as objects |
| `captions`, `assets`, `frames`, `cover`, `version` | the number of `captions` or `entries`, `times_s`, `at_s` with `settings`, and `version` |

A new command needs no code for this, because every message that it prints with `console.py` or `print` is collected. It can add more:

- `console.show(table, name=values)` prints a table, and with `--json` it gives the values instead. `console.provide(name=value)` only gives the values.
- `console.wrote(path)` adds a file. The messages `[OK] rendered: <path>` and `[OK] saved ...: <path>` do it by themselves.
- `console.row(ok, name, message)` prints the result of a check. A failure can have many lines and stays one message.
- An error with several problems is a `SpecError` with a list of them. Each problem becomes a message.
- A new message gets its code in `src/reelskit/cli/codes.py` and a row in the list below. A test keeps the two equal.
- The pattern of a message that holds a text of the user starts with `^` and ends with `$`: `^caption \d+: no time: '.*'$`. When a name
  comes first, the pattern ends with the fixed words and `$`: `: duplicate id$`. Then no caption or name can give another code. Add
  such a message to `UserTextTests` in `tests/test_codes.py`.

### Message codes

| Code | Example |
|---|---|
| `command.stopped` | `stopped by the user` |
| `command.crashed` | `unexpected error: ZeroDivisionError: division by zero` |
| `command.help` | `usage: reels check [-h] [--json] project_dir` |
| `argument.missing` | `the following arguments are required: project_dir` |
| `argument.unknown` | `unrecognized arguments: --fast` |
| `argument.invalid` | `argument --size: invalid choice: '8k' (choose from 720p, 1080p, 4k)` |
| `argument.no_effect` | `--workers works only with motion.json, and data/film.json is rendered by its film provider` |
| `program.missing` | `ffmpeg was not found in PATH. Install it and try again.` |
| `program.failed` | `ffmpeg failed: Error opening output file` |
| `page.not_ready` | `the film page did not start: window.film.ready did not finish within 30 s. No request is open, so check the promises in ready` |
| `page.not_started` | `the film page did not start: window.film is missing` |
| `page.not_loaded` | `cannot load work/projects/my-film/film/index.html (status 404)` |
| `page.failed` | `the film page failed at 1.5 s: ReferenceError: title is not defined` |
| `page.slow` | `the film page needs more than 30 s to draw 1.5 s of the film, look for an endless loop in its code` |
| `page.not_captured` | `the browser cannot capture 1.5 s of the film: Target closed` |
| `score.failed` | `score.py, line 12: NameError: name 'note' is not defined` |
| `score.no_compose` | `score.py has no compose() function` |
| `score.no_sound` | `compose() in score.py returns nothing, end it with return and the sound` |
| `score.type` | `motion.json: score must be a Python file with a compose() function, not film/song.wav` |
| `name.unknown` | `reel.json: unknown platform 'vimeo'. Available: all, instagram, tiktok, youtube` |
| `file.missing` | `missing file: work/projects/my-film/data/reel.json` |
| `file.system_error` | `[Errno 13] Permission denied: 'out/cover.png'` |
| `file.removed` | `removed: brand/old-logo.png` |
| `json.encoding` | `film.json: is not saved as UTF-8, save it again with the UTF-8 encoding` |
| `json.syntax` | `reel.json: invalid JSON: Expecting ',' delimiter: line 4 column 3 (char 58)` |
| `json.unknown_field` | `reel.json: unknown field qualty, did you mean quality?` |
| `json.missing_field` | `reel.json: missing fields: elements` |
| `json.wrong_type` | `film.json: fps must be a whole number` |
| `json.not_object` | `reel.json: must hold a JSON object` |
| `project.created` | `project created: work/projects/my-film` |
| `project.next_steps` | `` It already has a short sample film. Next steps:\n1. run `reels render work/projects/my-film` `` |
| `project.exists` | `project already exists: work/projects/my-film` |
| `project.missing` | `no such project: work/projects/my-film` |
| `project.slug` | `` a slug may contain only lowercase letters, digits and hyphens, e.g. `summer-in-gdansk` `` |
| `project.valid` | `configuration and margins are valid` |
| `setting.format` | `reel.json: format must be 9:16` |
| `setting.fps` | `reel.json: fps must be one of: auto, 24, 25, 30, 50, 60` |
| `setting.duration` | `reel.json: duration_s must be a number from 3 to 180` |
| `setting.layout_size` | `motion.json: width and height must be 1080 x 1920, choose the output with --size` |
| `setting.loudness` | `motion.json: audio_lufs must be from -70 to -5, not 0` |
| `setting.motion_blur` | `motion.json: samples must be 1 or more` |
| `margin.left` | `title: left edge at 100 px, minimum is 130 px` |
| `margin.right` | `title: right edge at 980 px, maximum is 950 px` |
| `margin.top` | `title: top edge at 100 px, the apps cover everything above 288 px` |
| `margin.bottom` | `title: bottom edge at 1800 px, the apps cover everything below 1248 px` |
| `element.size` | `title: y and height must be set together` |
| `film.missing` | `no motion.json or film.json in work/projects/my-film/data` |
| `film.two_files` | `motion.json is rendered and film.json is not: delete data/motion.json to render film.json` |
| `film.length_differs` | `different film lengths: 4 s in reel.json (duration_s), 6 s in motion.json (duration). The render uses motion.json, set the same length everywhere` |
| `film.no_scenes` | `film.json: scenes is empty, add at least one scene` |
| `film.color` | `film.json: invalid background color: #10101` |
| `composition.missing` | `film.json: missing composition: film/index.html (give the path to its HTML file)` |
| `composition.provider` | `film.json: composition needs the provider 'hyperframes', not 'ffmpeg'` |
| `composition.unused_fields` | `film.json: scenes, font: not used with a composition, put them in its HTML file` |
| `composition.length` | `the composition ends at 5 s, but duration_s in film.json is 6` |
| `composition.no_picture` | `the composition has no picture at 5.5 s` |
| `scene.time` | `film.json: scenes item 1: scene 'Hello': start must be lower than end` |
| `scene.after_film` | `film.json: scene 2 ends after the film (9 s > 4 s)` |
| `scene.empty` | `film.json: scenes item 2: scene text cannot be empty` |
| `scene.text_size` | `film.json: scene 1: size is 9, it must be from 16 to 1464 px` |
| `scene.text_height` | `film.json: scene 1: the text is 2100 px high, more than the frame, use fewer lines or a smaller size` |
| `scene.text_position` | `film.json: scene 1: y is 1900, it must be from 0 to 1812 px to keep the whole text in the frame` |
| `scene.fade` | `film.json: scene 1: fade_s is 5, it must be from 0 to 2 s, the length of the scene` |
| `scene.box` | `film.json: a box in scene 1 leaves the frame` |
| `scene.overlap` | `film.json: the texts of scenes 1 and 2 overlap from 1 to 2 s, change y of one of them or its time` |
| `font.missing` | `film.json: missing font file: work/assets/fonts/Main.ttf (put it in work/assets/fonts)` |
| `font.characters` | `film.json: scene 1: characters missing in Main.ttf, use another font or change the text: ż (U+017C)` |
| `font.not_checked` | `film.json: Main.otf has its table of characters in an unknown format, so its characters were not checked` |
| `logo.missing` | `film.json: missing logo file: work/assets/brand/logo.png (put it in work/assets/brand)` |
| `logo.size` | `film.json: scene 1: logo w is 0, it must be at least 1 px` |
| `logo.outside` | `film.json: the logo in scene 1 leaves the frame: 400 px wide at x 900 and y 300, the frame is 1080 x 1920 px` |
| `logo.unreadable` | `cannot read the logo logo.svg, save it as PNG` |
| `audio.missing` | `film.json: missing audio file: work/assets/music/song.wav (put it in work/assets/music)` |
| `audio.license` | `` film.json: work/assets/music/song.wav has no license in an asset manifest, run `reels assets scan` and fill in its license `` |
| `audio.volume` | `film.json: audio: volume must be above 0 and at most 1` |
| `audio.time` | `audio starts at 40 s, but song.wav lasts 30.0 s` |
| `audio.fades` | `film.json: audio: the fades are longer than the film` |
| `audio.unreadable` | `cannot read any sound from song.wav` |
| `audio.silent` | `the chosen part of song.wav is silent` |
| `footage.skipped` | `footage/clip.mov is left out of the recommendation: the file is empty` |
| `footage.unusable` | `no clip can be used, so the recommendation is the same as without footage` |
| `footage.not_analysed` | `ffprobe not found in PATH, so the footage cannot be analysed` |
| `footage.few_frames` | `clip.mov: saved as 60 fps, but shows about 30 new frames/s` |
| `footage.soft_crop` | `clip.mov: a full-screen vertical crop is enlarged 1.8 times and looks soft` |
| `recommend.reason` | `30 fps: it is the safe choice for most reels.\n1080p: it is sharp on a phone and every platform accepts it.` |
| `recommend.choose` | `To choose yourself: reels render <project> --fps 60 --size 1080p --quality standard` |
| `platform.width` | `4k is 2160 px wide, the limit for instagram is 1920 px.` |
| `platform.bitrate` | `4k peaks at 68 Mbps, the limit for instagram is 25 Mbps.` |
| `output.folder` | `cannot save to out, it is a folder: give --out a file name that ends with .mp4` |
| `output.file_type` | `--out must end with .mp4, not 'film.mov'` |
| `output.locked` | `cannot replace out/my-film.mp4: close the program that has it open, remove its write protection or choose another --out` |
| `output.full_render` | `a preview cannot replace the full render out/my-film.mp4, choose another --out` |
| `moment.outside` | `99 s is outside the film, choose a moment from 0 to less than 4 s` |
| `moment.short` | `1 to 1.01 s is shorter than one frame` |
| `render.preview` | `file size and loudness are checked only for the whole film.` |
| `render.done` | `rendered: work/projects/my-film/out/my-film.mp4` |
| `render.file_size` | `file size 4.2 MB (all: limit 300 MB)` |
| `frames.motion_only` | `` reels frames works only with motion.json, and data has only film.json: look at one frame with `reels cover --at 1` or at a part with `reels render --from 0 --to 3` `` |
| `file.saved` | `saved the cover, 1080p (1080 x 1920): out/cover.png` |
| `loudness.measured` | `loudness -14.1 LUFS (target -14)` |
| `loudness.silent` | `the sound track is silent: my-film.mp4` |
| `loudness.no_sound` | `the file has no sound track: my-film.mp4` |
| `loudness.no_result` | `ffmpeg printed no loudnorm result` |
| `captions.imported` | `12 captions imported to work/projects/my-film/data/captions.json` |
| `captions.valid` | `12 captions have correct times` |
| `captions.encoding` | `film.srt was read as Windows-1250. Check the special characters.` |
| `captions.not_imported` | `no work/projects/my-film/data/captions.json, import an SRT file first: reels captions work/projects/my-film <file.srt>` |
| `captions.other_saved` | `work/projects/my-film/data/captions.json holds other captions, add --replace to overwrite them` |
| `captions.no_captions` | `the file has no captions` |
| `captions.no_time` | `caption 2, after 0:02.000: cannot read the time: '00:00:02 -> 00:00:04'` |
| `captions.no_empty_line` | `caption 2 (0:02.000 to 0:04.000): an empty line is missing before the next caption` |
| `captions.no_text` | `caption 2 (0:02.000 to 0:04.000): has no text` |
| `captions.before_film` | `caption 1 (-0:01.000 to 0:02.000): starts before the film` |
| `captions.after_film` | `caption 2 (0:02.000 to 0:09.000): ends after the film, which lasts 0:04.000` |
| `captions.reversed` | `caption 2 (0:04.000 to 0:02.000): ends before it starts` |
| `captions.overlap` | `caption 2 (0:01.000 to 0:04.000): overlaps caption 1, 0:02.000 is its end` |
| `captions.too_fast` | `captions.json: caption 1 (0:00.000 to 0:01.000): 60 characters in 1.0 s, readers need 3.5 s` |
| `assets.valid` | `assets: 4 entries match the manifest` |
| `assets.scanned` | `saved 4 entries. Fill in the license and source fields by hand.` |
| `assets.moved` | `moved: music/song.wav -> music/intro.wav` |
| `assets.entry_removed` | `removed the old entry of music/song.wav (license: CC0), another entry has this file now` |
| `assets.not_found` | `the scan did not find music/song.wav, and no new file has the same content. Its entry stays in manifest.json (license: CC0): put the file back or delete the entry` |
| `assets.wrong_folder` | `skipped song.wav, move it to music/` |
| `assets.no_entry` | `1 file has no entry, because the scan reads only brand/, copy/, fonts/, music/, photos/ and video/` |
| `assets.path` | `asset path is not allowed: ../song.wav` |
| `assets.duplicate` | `song: duplicate id` |
| `assets.kind` | `song: unknown kind 'melody'` |
| `assets.license` | `song: missing license (required for music)` |
| `assets.changed` | `song: SHA-256 does not match the manifest (was the file changed?)` |
| `skills.valid` | `15 skills` |
| `skills.copied` | `copied: .agents/skills/reel-brief` |
| `skills.not_needed` | `codex reads .agents/skills directly, nothing to copy` |
| `skills.no_repository` | `reels skills list needs a clone of the repository, and there is no .agents/skills with src/reelskit in this folder or a folder above it` |
| `skills.no_folder` | `missing folder .agents/skills` |
| `skills.header` | `reel-brief: the file must start with a --- header` |
| `skills.name` | `reel-brief: name must match the folder` |
| `skills.no_description` | `reel-brief: missing description` |
| `skills.damaged_record` | `.reels-sync.json is damaged, delete it and sync again: Expecting value: line 1 column 1 (char 0)` |
| `skills.own_folder` | `reel-brief was not created by a sync, rename or remove it first` |
| `events.damaged` | `work/analytics/events.jsonl, line 3: not a complete event, skipped` |
| `webhook.listening` | `listening on http://127.0.0.1:8787 (Ctrl+C to stop)` |
| `token.missing` | `missing token. Set the environment variable REELS_WEBHOOK_TOKEN. Never store tokens in files.` |
| `token.short` | `the token in REELS_WEBHOOK_TOKEN is too short (minimum 16 characters)` |
| `provider.unavailable` | `provider hyperframes is not available on this computer: install Node.js 22.19 or newer` |
| `chromium.missing` | `Chromium is not installed. Run: playwright install chromium` |
| `chromium.broken` | `Chromium is installed but does not start. Run: playwright install chromium` |
| `packages.missing` | `missing packages: numpy, scipy. Run: python -m pip install "zawstudioReelsKit[motion]"` |
| `doctor.python` | `python: 3.14 (requires 3.14+)` |
| `doctor.ffmpeg` | `ffmpeg: found, with every needed filter and encoder` |
| `doctor.work_folder` | `work folder: can be written` |
| `doctor.packages` | `packages: numpy, scipy and playwright are installed` |
| `doctor.chromium` | `chromium: version 141.0 starts` |
| `doctor.hyperframes` | `hyperframes: is not installed, optional` |
| `doctor.engines` | `ready engines: motion, ffmpeg` |
| `ci.result` | `CI: all checks passed` |
| `ci.check` | `tests: 505 tests passed` |
| `output.table` | `Name  Size\n----  ----\nA     1` |
| `other` | every message without a code of its own |

## Browser

The project page in `site/` is static, without scripts or external fonts. There is no dashboard. Adding one needs a separate decision and a section here.
