# 13. Render settings

The kit recommends a frame rate and an output size, explains why, and leaves the decision to you. The code is in `src/reelskit/delivery/`.

```mermaid
flowchart LR
    content[Content type] --> advice[Recommendation]
    platform[Platform limits] --> advice
    footage[Clips in video/] --> advice
    advice --> settings[Render settings]
    files[reel.json, motion.json] --> settings
    defaults[reels.toml] --> settings
    flags[--fps --size --quality] --> settings
    settings --> engine[Render engine]
```

```sh
reels profiles
reels recommend work/projects/<slug>
reels render work/projects/<slug> --fps 60 --size 1080p --quality standard
```

## Who decides

The first source that names a value wins. The [shape](#shape) comes from `--ratio` or from `format` in `reel.json`.

1. the flag of `reels render`,
2. `fps` in `motion.json` or `film.json`,
3. `fps` and `resolution` in `reel.json`,
4. the recommendation, when the value is `auto`.

The quality comes from the flag, `quality` in `reel.json`, [`reels.toml`](#your-own-defaults) or is `standard`. `--quality draft` renders at 720p unless you also give `--size`. The render prints every value with its source.
The clips in `video/` are read only when the recommendation is needed, so a render with `--fps` and `--size` skips them.

## Shape

A film is 9:16. The same project also gives the other shapes that feeds and players use:

| `--ratio` | Layout | `720p` | `1080p` | `4k` |
|---|---|---|---|---|
| `9:16` | 1080 × 1920 | 720 × 1280 | 1080 × 1920 | 2160 × 3840 |
| `4:5` | 1080 × 1350 | 720 × 900 | 1080 × 1350 | 2160 × 2700 |
| `1:1` | 1080 × 1080 | 720 × 720 | 1080 × 1080 | 2160 × 2160 |
| `16:9` | 1920 × 1080 | 1280 × 720 | 1920 × 1080 | 3840 × 2160 |

```sh
reels check work/projects/<slug> --ratio all
reels frames work/projects/<slug> --ratio 4:5 --zones
reels render work/projects/<slug> --ratio 4:5
```

The film is laid out again and not cropped, so no text is cut off. The shorter side of the layout is always 1080 px, so letters keep their size.

- **Text film:** the kit [moves the texts and boxes](02-pipeline.md#positions-for-another-shape), and `ratios` holds your own positions.
- **Animated film:** the page reads `film.width`, `film.height` and `film.ratio`, or uses CSS, see [Shape of the page](03-providers.md#shape-of-the-page).
- **Commands:** `render`, `frames`, `cover`, `preview-image`, `review`, `recommend` and `check` accept `--ratio`. Only `check` accepts `all`.
- **Files:** another shape has its name in the file, so it never replaces the film: `out/<name>.4x5.mp4`, `out/<name>.4x5.preview.mp4`, `out/frames.4x5.png`, `out/cover.4x5.png`.
- **Default:** `format` in `reel.json` is the shape without `--ratio`. [`reels list`](02-pipeline.md#list-of-projects) shows the renders and checks of this shape only.

`reels check --ratio all` checks the own shape first. A message that is only about another shape starts with its name, for example `4:5: `.
For an animated film add `--deep`, because only the page knows where its text is.

## Your own defaults

`reels.toml` holds values that you do not want to repeat for every film. Each line is optional:

```toml
platform = "instagram"
quality = "draft"
workers = 4
language = "pl"
output = 'D:\films'
```

| Name | Value | Without it |
|---|---|---|
| `platform` | where a film is published, one of the [platforms](#platform-limits); `reels init` writes it to `reel.json` | `all` |
| `quality` | `draft`, `standard` or `master` | `standard` |
| `workers` | browsers that draw an animated film at the same time, 1 or more | `6` |
| `language` | language of your films as a code, such as `pl` or `en-US`; the kit checks and shows it, but no command uses it yet | not set |
| `output` | folder for finished films, see below | `out/` in every project |

The kit reads the file in the folder where you run `reels`, which is the main folder of the repository, and a second one in your user
folder: `%USERPROFILE%` on Windows, `~` on macOS and Linux. The first of these that has a value decides:

1. the option of the command,
2. the file of the project, such as `reel.json`,
3. `reels.toml` in the folder where `reels` runs,
4. `reels.toml` in your user folder,
5. the built-in value.

`reels config set <name> <value>` checks the name and the value and saves them in `reels.toml` of the folder where `reels`
runs, and creates the file when it is missing. Other lines and comments stay. It does not change the file in your user folder.

```sh
reels config set quality draft
reels config set workers 4
```

`reels config` shows every value with its source, and `reels config work/projects/<slug>` also reads the file of that project:

```text
Setting   Value                      Source             What it is
--------  -------------------------  -----------------  -----------------------------------------------------------
platform  tiktok                     set in reel.json   where a film is published
quality   draft                      set in reels.toml  quality of a render
workers   6                          built-in value     browsers that draw an animated film at the same time
language  not set                    built-in value     language of your films, no command uses it yet
output    D:\films\summer-in-gdansk  set in reels.toml  folder that gets a folder with the results of every project
```

- **Older projects:** up to version 0.3 `reels init` wrote `"quality": "standard"` into `reel.json`. That value still wins, so delete the
  line when `reels.toml` should decide. New projects do not have it.
- **Finished films in another folder:** with `output` every project gets a folder with its name there, for films, covers, previews and
  saved versions. The path starts at the folder of the `reels.toml` that holds it, and `~` is your user folder. Films that are already in
  `out/` stay there, so move them if `reels list` and `reels versions` should see them.
  Git ignores `work/`, so `work/films` keeps your films out of the repository.
- **Two projects with the same folder name:** the folder in `output` belongs to the project that used it first, and the small file
  `.reels-project.json` in it holds the path of that project. A command that would save there for another project, or read from there,
  stops before its work and names both. Rename one of the two project folders, also in the paths of its `motion.json` or `film.json`,
  or choose another `output`. `reels render --out` still saves a film anywhere. When the first project no longer exists at its path, the next one takes the folder over with everything in it.
  So after you move or rename a project, rename its folder in `output` in the same way.
- **A draft from `reels.toml`** renders at 720p only when `resolution` in `reel.json` is `auto`. A size in the project wins over your defaults.
- **Mistakes:** an unknown name gives a warning with the closest match. A wrong value or a file that is not valid TOML stops the
  command, so no film gets settings that you did not want.
- **No secrets:** a name such as `token`, `password` or `api_key` stops the command too. A token belongs in an
  [environment variable](05-access-tokens.md).

The code is in `src/reelskit/defaults.py`. A new setting is one entry in `SETTINGS` and one call of `choose`.

## Frame rate

| Content | Frame rate | Why |
|---|---|---|
| `gaming`, `sport`, `screen-recording`, `fast-graphics` | 60 | fast motion in smaller steps |
| `brand`, `talking-head`, `cinematic`, `slideshow` | 30 | calm motion; extra frames add only file size |

Footage can change the result:

- 60 fps is recommended only when at least half of the footage has that many **real** frames. `fast-graphics` is drawn by the engine, so footage does not limit it.
- The output divides evenly into the footage: 24 fps for a 24 fps film, 25 or 50 fps for European cameras. This avoids stutter.
- Without a content type the footage decides, and without footage the answer is 30 fps.

A file that cannot be used gives one `[WARN]` with its name and the reason, and the other clips decide. This covers files that are
damaged, not fully copied, empty or locked, playlists with the name of a video, and files without a video stream, a frame rate or
a duration. When no clip is left, the recommendation is the same as without footage, and a second `[WARN]` says so.
A missing `ffmpeg` or `ffprobe` is still an error.

### Real frames

A file saved as 60 fps may show each picture twice. `delivery/footage.py` compares neighbouring frames in the middle six seconds of a clip.
A frame that changes four times less than its neighbours counts as a repeat. Pauses are left out. The result is an estimate, so check a surprising one by eye.

### Changing frame rate

Phones and screen recorders drop pictures when they are busy or when it is dark. `reels recommend` names such a clip and says what will happen:

```text
Note: clip-02.mov: its frame rate changes around 30 fps, so the render converts it to the fps of the film and keeps the sound in place.
```

You do not have to convert the clip yourself. The render takes the picture that belongs to the time of each film frame, and the sound follows its own time stamps.
A clip counts as changing when more than 1% of its length has other distances between the pictures than the usual one, with a tolerance of 10%.
The recommendation then uses the usual frame rate and not the average, which is too low. `delivery/frame_rate.py` reads the header of an MP4 or MOV file first.
Only when the header leaves a doubt, and for other formats, it reads the times of all pictures, which takes longer for a large file. A file that does not store them all, such as some AVI files, is not named.

### HDR clips

Many phones record HDR, as HLG or as PQ. `reels recommend` names such a clip:

```text
Note: clip-02.mov is HDR, it will be converted to the normal colors of the film.
```

You do not have to convert the clip yourself. Every render, preview and cover does it in the same way, and [03-providers.md](03-providers.md#ffmpeg-ready-tested) says how.
The conversion of a 4K HLG clip is slow: about 2.4 s of processor time for each picture, against 0.6 s in 1080p, when ffmpeg has no `libplacebo`.

## Size

| Size | Pixels | Peak bitrate | Recommended when |
|---|---|---|---|
| `720p` | 720 × 1280 | 12 Mbps | drafts, and films for `x` |
| `1080p` | 1080 × 1920 | 25 Mbps | always, unless the row below applies |
| `4k` | 2160 × 3840 | 68 Mbps | the platform is `youtube` and every clip keeps at least the pixels of `4k` after its crop to the shape |

The pixels in the table are those of 9:16, and [Shape](#shape) lists the others. Scenes are always laid out in the layout of the shape. The size changes only the output, so margins and positions stay valid.
Text and vector shapes are drawn again at the chosen size. A WebGL canvas stays at 1080p unless the page calls `renderer.setPixelRatio(devicePixelRatio)`.

### Small sources

`reels check` warns about each clip, fill image and logo of `film.json` that the render enlarges, and gives the factor, for example `2.0 times`. It uses `resolution` of `reel.json`, or without it the recommended size before the footage is looked at.
The clips are read with `ffprobe`. The pictures and videos of an animated film are not checked, because its page decides how large they are.

## Quality

| Quality | CRF | Motion blur samples at 30 / 60 fps |
|---|---|---|
| `draft` | 23 | 1 / 1 |
| `standard` | 16 | 16 / 8 |
| `master` | 12 | 24 / 12 |

The time between samples is constant, so blur looks equally smooth at every frame rate. `samples` in `motion.json` is used until you pass `--fps` or `--quality`.
When the first and last sample of a frame are identical, nothing moves and the samples in between are not captured.

### Automatic quality

`reels render <project> --quality auto` chooses the CRF for this film instead of taking a fixed number. It first renders short samples without loss, a tenth of the film and at least one second, with one shutter sample per frame, so an animated film has no motion blur in them. It encodes them with several CRF values and compares each with its original by XPSNR. The candidates have a rate buffer of a quarter of a second, because a full buffer lets a short sample use far more than the bitrate limit of the size and look better than the film will. It then renders the whole film with the standard motion blur and the highest tried CRF that keeps the weakest sample at 40 dB or more. The values are 12 to 28, a higher one gives a smaller file.

The command prints the chosen CRF, the measured value, the weakest frame of the samples with its time, and the extra time. Only the samples are measured, so a hard moment between them can be weaker. Heavy grain can stay below 40 dB even at CRF 12, because the bitrate limit of the size holds the file back; a warning says so. The extra time depends on the film, because the samples need their own browser, soundtrack and encodes. It can be more than the whole render of a short film.

Measured on 2026-12-31 on one Windows computer with 16 threads, 1080p, 30 fps. The quality of the whole film is XPSNR against the same film rendered without loss:

| Film | `standard` | `auto` |
|---|---|---|
| [text-film](../../examples/text-film/), 10 s | 0.40 MB, 58.7 dB | 0.30 MB, 47.6 dB |
| [animated-film](../../examples/animated-film/), 12 s | 1.70 MB, 53.7 dB | 1.01 MB, 45.4 dB |
| [logo-draw](../../examples/logo-draw/), 5 s | 0.16 MB, 57.6 dB | 0.08 MB, 49.9 dB |
| a gradient with light grain, 10 s | 4.66 MB, 38.0 dB | 33.65 MB, 41.1 dB |
| the same with twice the grain | 33.08 MB, 37.6 dB | 33.20 MB, 37.7 dB, warns |

The grain was made with the `noise` filter of ffmpeg on the brightness, strength 3 and 6.

Extra time of `auto` on 2027-01-01, on one Windows computer with 16 threads that also ran other work, each film rendered from scratch with `--no-cache`:

| Film | Runs | Extra time, seconds | Share of the render |
|---|---|---|---|
| animated-film | 3 | 10 to 21 | 13 to 29% |
| logo-draw | 3 | 10 to 14 | 40 to 41% |
| text-film | 3 | 5 to 7 | 104 to 140% |
| light grain | 2 | 10 | 40 to 42% |
| twice the grain | 2 | 11 to 13 | 46 to 54% |

An animated film that is rendered again takes its frames from the [cache](#continuing-a-render), so the render is short and the share is higher: 112 to 143% for animated-film and logo-draw in two runs each. A text film draws its frames quickly, so its share is high in every run.

An ffmpeg without the `xpsnr` filter renders with `standard` quality and says so. `--quality auto` works only for the whole film in `reels render`, not in `reel.json`.

## Platform limits

`platform` in `reel.json` names the place where the film goes. `all` stands for `instagram`, `tiktok` and `youtube` together, with the strictest
value of the three. The other names are not part of it, so a film for one of them needs its own name.

| `platform` | Length | Frame rate | Picture and file | Shapes | Read on | Source |
|---|---|---|---|---|---|---|
| `instagram` | 3 s to 15 min | 23 to 60 fps | width up to 1920 px, 25 Mbps, 300 MB | every shape | 2026-12-22 | [Reel specifications](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) |
| `tiktok` | up to 10 min | 23 to 60 fps | 360 to 4096 px, 4 GB | every shape | 2026-12-22 | [Media requirements](https://developers.tiktok.com/doc/content-posting-api-media-requirements) |
| `youtube` | up to 3 min for a Short | as recorded | no limits stated; recommends 8 or 12 Mbps for 1080p and 35 to 68 Mbps for 4K | a Short is vertical or square, 16:9 becomes a normal video | 2026-12-22 | [Upload settings](https://support.google.com/youtube/answer/1722171?hl=en), [Shorts](https://support.google.com/youtube/answer/15424877?hl=en) |
| `facebook` | 3 to 90 s | 24 to 60 fps | at least 540 × 960, recommends 1080 × 1920 | 9:16 | 2026-12-25 | [Publishing reels](https://developers.facebook.com/documentation/video-api/guides/reels-publishing) |
| `linkedin` | 3 s to 10 min | 10 to 60 fps | up to 4096 × 2304, 30 Mbps, 5 GB | every shape | 2026-12-25 | [Videos on Pages](https://www.linkedin.com/help/linkedin/answer/a1311816) |
| `x` | 0.5 s to 20 min | up to 60 fps | recommends 720 × 1280, 1280 × 720 or 720 × 720, 512 MB | every shape | 2026-12-25 | [Best practices](https://docs.x.com/x-api/media/quickstart/best-practices), [MP4 upload](https://docs.x.com/x-api/media/quickstart/media-upload-chunked) |
| `threads` | up to 5 min | 23 to 60 fps | width up to 1920 px, 100 Mbps, 1 GB | every shape | 2026-12-25 | [Threads posts](https://developers.facebook.com/docs/threads/posts/) |
| `pinterest` | 4 s to 5 min | not stated | recommends 1080 × 1920 | 9:16, 4:5 or 1:1 | 2026-12-25 | [Pin specifications](https://help.pinterest.com/en/article/review-pin-specs) |
| `snapchat` | 5 s to 5 min | not stated | every size, 1 GB | every shape | 2026-12-25 | [Spotlight uploads](https://developers.snap.com/marketing-api/Public-Profile-API/ProfileAssetManagement) |

All of them take MP4, the only file that the kit writes, and every frame rate that it offers. `reels profiles` prints the same numbers.

The limits describe uploads through an API, on LinkedIn to a Page and on Pinterest in the browser. The apps may behave differently,
so the messages say whose limit it is, for example `the limit for facebook is 90 s for uploads through its API`:

- **Facebook:** reels made in the app have [no limit of length or format](https://about.fb.com/news/2025/06/making-it-easier-create-videos-facebook/) since 2025.
- **LinkedIn:** a [member](https://www.linkedin.com/help/linkedin/answer/a548372) can post up to 15 minutes, a Page up to 10.
- **X:** subscribers can upload longer and larger files. 1080p plays only from their accounts, so `reels recommend` advises `720p`. The pages of the X help center did not open for us, so
  their numbers are not here.

None of the pages above states a loudness for normal posts (checked on 2026-12-25), so every platform uses the [target of the project](02-pipeline.md#loudness-target) or −14 LUFS.
Snapchat names −16 LUFS, but only for the sound of [ads](https://businesshelp.snapchat.com/s/article/top-snap-specs?language=en_US).

| Moment | What the kit does |
|---|---|
| `reels check` | `[WARN]` when the film is too long, too short or has another shape than the platform asks for |
| `reels recommend`, before a render | a note for the same, and for a size that breaks a limit |
| after a render | `[FAIL]` when the file is too large |

`reels recommend --platform facebook` compares a film with another platform without changing the project. `Render uses` still shows what a render of the project takes.
`reels export --platform facebook,x` makes the files for [several platforms](02-pipeline.md#files-for-several-platforms), each in the settings recommended for it.

A limit can change at any time. Six months after the day in the table `reels recommend` and `reels profiles` warn that somebody should read the
sources again.

### Post text

`reels check` and `reels export` compare `publish.md`, or `publish.<platform>.md`, of the project with these limits and give a `[WARN]`. With `all`, `reels check` looks at `instagram`, `tiktok` and `youtube`.

| `platform` | Characters | Hashtags | Read on | Source |
|---|---|---|---|---|
| `instagram` | 2200 | 30 | 2026-12-27 | [Media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) |
| `tiktok` | 2200 UTF-16 units | not stated | 2026-12-27 | [Direct post](https://developers.tiktok.com/doc/content-posting-api-reference-direct-post) |
| `youtube` | 5000 (description) | 60, above it all are ignored | 2026-12-27 | [Videos](https://developers.google.com/youtube/v3/docs/videos), [Hashtags](https://support.google.com/youtube/answer/6390658?hl=en) |
| `linkedin` | 3000 | not stated | 2026-12-27 | [Post and share updates](https://www.linkedin.com/help/linkedin/answer/a528176) |
| `x` | 280, a link counts 23, an emoji 2 | not stated | 2026-12-27 | [Counting characters](https://docs.x.com/fundamentals/counting-characters) |
| `threads` | 500, an emoji counts its UTF-8 bytes | 1, only the first works | 2026-12-27 | [Threads posts](https://developers.facebook.com/docs/threads/posts/) |
| `pinterest` | 800 | not stated | 2026-12-27 | [Pin specifications](https://help.pinterest.com/en/article/review-pin-specs) |
| `snapchat` | 160 | not stated | 2026-12-27 | [Spotlight uploads](https://developers.snap.com/marketing-api/Public-Profile-API/ProfileAssetManagement) |

The [reels guide of Facebook](https://developers.facebook.com/documentation/video-api/guides/reels-publishing) names no limit, so `facebook` is not compared. The whole file is counted as the post text.
The counts of X and Threads are close to theirs, not exact for every symbol.

## Covered zones

Every app draws its buttons, profile name and description over the video. `reels check` reports elements and [captions of a text film](02-pipeline.md#captions-of-a-text-film) that enter these zones,
and `reels frames --zones` shades them on the review sheet. The [named places](02-pipeline.md#position-of-the-texts) of a text film avoid them.
`reels check` ends with `[FAIL]` then. `reels frames` and a render of the whole text film print the same messages as `[WARN]` and draw it, because the film may be meant so.

| Platform | Top | Bottom | Left | Right | Free area | The zones are |
|---|---|---|---|---|---|---|
| `instagram` | 269 px | 672 px | 65 px | 65 px | y 269 to 1248, x 130 to 950 | published |
| `tiktok` | 240 px | 660 px | not stated | not stated | y 240 to 1260, x 130 to 950 | measured |
| `youtube` | 288 px | 672 px | not stated | not stated | y 288 to 1248, x 130 to 950 | measured |
| `all` | 288 px | 672 px | not stated | not stated | y 288 to 1248, x 130 to 950 | the strictest of the three above |
| `facebook` | 269 px | 672 px | 65 px | 65 px | y 269 to 1248, x 130 to 950 | published |
| `pinterest` | 270 px | 790 px | 65 px | 195 px | y 270 to 1130, x 130 to 885 | published |
| `snapchat` | 192 px | 672 px | 65 px | 162 px | y 192 to 1248, x 130 to 918 | published |
| `linkedin`, `x`, `threads` | 288 px | 672 px | not stated | not stated | y 288 to 1248, x 130 to 950 | not published, the kit uses those of `all` |

- **Sides:** the 130 px margin stays free on every platform. Pinterest and Snapchat draw wider buttons on the right, so there the free area ends earlier. A text with
  `"align": "right"` ends at 950 px, so `reels check` refuses it for these two. Use `left` or `center`.
- **Snapchat:** its buttons cover the right side only in the lower part of the picture. The kit keeps the right side free from top to bottom, because one simple area is easier to follow.
- **Not published:** LinkedIn, X and Threads name no zones. The values of `all` are a precaution and not a fact about these apps, and `reels check` says so.

[Research, section 6](../research.md#6-zones-covered-by-the-apps) lists the sources and their limits.

### Other shapes

The sources describe films that fill the phone. For another shape the kit calculates the zones with one assumption, which we did not check in the apps:
the film is as wide as the phone and stands in the middle of its height, so the buttons and descriptions reach less of it. The 130 px margin stays free on every side.

| Shape | Top | Bottom | Free height with `all` |
|---|---|---|---|
| `4:5` | 130 px | 387 px, `tiktok` 375 px, `pinterest` 505 px | 130 to 963 |
| `1:1` | 130 px | 252 px, `tiktok` 240 px, `pinterest` 370 px | 130 to 828 |
| `16:9` | 130 px | 130 px, `pinterest` 238 px | 130 to 950, from 130 to 1790 px across |

## Text in animated films

A text film has its margins in numbers. An animated film places text with code, so `reels check <folder> --deep` opens the page
in Chromium and reads the boxes of all visible text. It compares them with the 130 px margins and with the covered zones of
`platform`:

```text
[FAIL] "Order today" leaves the safe area by 24 px at 6.2 s: its left edge is at 106 px, the limit is 130 px
```

- **Result:** `reels check --deep` ends with `[FAIL]`, the same as `reels check` for a text film. A render of the whole film
  does the same check in one of its own browsers and prints `[WARN]`, because the film may be meant so. A preview with `--from`
  or `--to` skips it.
- **Time:** only text that stays outside for half a second counts. Text may fly in and out through the margins. The number of
  pixels is the farthest place that the text keeps for that time.
- **Moments:** the check reads the page every half second, and ten times per second before and after a moment with text outside.
  So no longer stay is missed.
- **Text:** the check measures the letters as the browser paints them, with `transform`, `scale`, `rotate`, `zoom` and
  perspective, and also `<text>` in SVG. Words of one sentence give one message. The next text of the same element gives its own.
  Differences up to 4 px come from rounding and are ignored.
- **Not visible:** text with an opacity below 10 percent, hidden text, text without a size, text outside the frame and parts cut
  off by `overflow` or `clip-path: inset()` do not count. Text hidden in another way still counts, for example with
  `color: transparent`, `filter: opacity(0)` or `clip-path: circle(0)`. Use `opacity`, or `data-decor` as below.
- **Decoration:** add `data-decor` to an element that may leave the area, for example `<div class="pattern" data-decor>`. The check
  skips it with everything inside.
- **Cost:** the page must draw every moment that the check reads. We measured a page that needs about 60 ms for one picture. The
  check took 9 to 12 percent of a draft render. When text of such a page stays outside for seconds, the check follows it all the
  time and took up to 30 percent. With a light page it is below 1 percent.

The browser cannot measure text in a canvas, a picture, a video, a form field or the CSS property `content`. The check also does
not read text in an `iframe`, a shadow root or an SVG `<use>`. When the page has an `iframe` or an open shadow root,
`reels check --deep` says so. Look at such text with `reels frames <folder> --zones`. Text behind another element still counts as
visible.
### Size and reading time of texts

A text on a phone needs a size and enough time. `reels check` looks at text films, and `reels check --deep` at animated films, with the same limits:

- **Size:** at least 34 px in a frame 1080 px wide, and twice as much in a frame 2160 px wide. In an animated film the size counts with the scale of the element.
- **Time:** at most 20 characters for each second, and 17 when the film has Polish letters, as for captions. A text film counts while all of the text is on screen, from the end of its entrance to the start of its exit or fade-out. A text with an animation also needs at least 1 s, and each text gets one message about its time. An animated film is measured every 0.2 s while the text is fully visible, a text typed letter by letter counts as one, and of a number that counts only the value where it stops is read.

Each finding is a `[WARN]` such as `scene 3: 62 characters in 1.8 s, needs about 3.6 s`.

A logo written as text or small legal text is an exception: set `"fine_print": true` on a scene or a text of `film.json`, or add the attribute `data-fine-print` to an element of the page. Text in a canvas or a picture cannot be measured. Captions of `captions.json` have their own reading check.

## Video format

`reels render --codec h264|hevc|av1` chooses the format of the film. `"codec"` in `reel.json` sets it for a project,
and `reels export` uses that value. H.264 is the default and the one for upload. HEVC and AV1 give a smaller file for a
website or an archive. All three keep the BT.709 tags, and HEVC has the `hvc1` tag, so that Apple devices play it. The
file name stays the same, so use `--out` to keep two formats.

| Codec | Encoder of ffmpeg |
|---|---|
| `h264` | `libx264` |
| `hevc` | `libx265` |
| `av1` | `libsvtav1`, or else `libaom-av1` |

The command stops before the render when ffmpeg has none of the encoders of the codec.

One sample, the 12 s film of `examples/animated-film` at 1080 x 1920, 30 fps, standard quality and 4 browsers, on a
Windows computer that also ran other work, with `libaom-av1`, on 2026-12-28. The time is the whole command with the
browser capture, so compare it only roughly.

| Codec | File size | Time | SSIM against the H.264 film |
|---|---|---|---|
| `h264` | 1.7 MB | 91 s | 1 |
| `hevc` | 1.5 MB | 76 s | 0.999 |
| `av1` | 1.0 MB | 159 s | 0.999 |

Playback of rendered films was checked by scripts on Windows. On 2026-12-29 Microsoft Edge 159 played all three
formats, and the headless Chromium 161 of Playwright played H.264 and AV1, but not HEVC. On 2026-12-31, with the sample
film at 720p, the Firefox 162 of Playwright played H.264 and AV1 and gave a decode error for HEVC, and the WebKit 27.2 of
Playwright played H.264 and HEVC and gave a decode error for AV1. Edge and Chromium gave the same result as before. The
WebKit of Playwright is not Safari.

On 2027-01-01 the same sample film at 720p played for four seconds in all three formats in the release build of Firefox
162 in a window, taken from Mozilla's MSIX package without installing it, and in the headless Chrome for Testing 159,
which is Google's build of Chrome for automated tests. Both ran on one Windows computer with a GeForce RTX 5070. HEVC
often needs a decoder of the graphics card or of Windows, so another computer can give another result. Chrome for
Testing in a window and the release Firefox without a window sent no result, so nothing is known about them. Phones,
Safari and the installed Google Chrome were not checked, so open an HEVC or AV1 film where your viewers will watch it
before you rely on it.

`reels check` and `reels render` warn when a chosen platform does not list the format. What the official pages listed
on 2026-12-28:

| Platform | H.264 | HEVC | AV1 | Source |
|---|---|---|---|---|
| facebook | yes | yes | yes | [Reels publishing](https://developers.facebook.com/documentation/video-api/guides/reels-publishing) |
| instagram | yes | yes | not listed | [IG user media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) |
| tiktok | yes | yes | not listed | [Media requirements](https://developers.tiktok.com/doc/content-posting-api-media-requirements) |
| youtube | yes | not listed | not listed | [Recommended upload settings](https://support.google.com/youtube/answer/1722171?hl=en) |

The pages of the other platforms were not checked for this, so the kit warns for HEVC and AV1 there.

## Adding a choice

Add an entry to `CONTENT`, `RATIOS`, `SIZES`, `QUALITIES` or `PLATFORMS` in `delivery/profiles.py`, a test, and a row here. A platform limit, zone or loudness (`target_lufs`, `tolerance_lu`) needs an official source.

For a platform write the page into `sources` and the day on which you read it into `checked`. Leave a number out when the platform does not state it: `None` prints
"not stated". `zones_basis` says whether the zones are published, measured on a picture or template of the platform, or not published.
When you read the sources again, correct the numbers and set `checked` to the new day.

## Continuing a render

`reels render` keeps every finished part of a `motion.json` film, 24 frames long, in `work/.cache/render`. A render that stopped, after Ctrl+C or a power cut, draws only the parts that are missing and prints `reused 8 of 12 parts`.

The key of a part holds the settings, the time range, the versions of the kit, Playwright and ffmpeg, and the content of every file that the page can read: the project, `work/assets/`, `allow_folders` and the animation library. Any change there draws the whole film again, also when it touches only the last scene, because one script can change every moment. Results in `out/` of the project are not part of the key, so a page must not read them.

- `--no-cache` draws every frame and saves nothing.
- `--cache-limit 500MB` changes the size limit, 2 GB by default. The parts that were used the longest ago leave first.
- A film with `allow_network`, a preview of `film.json`, `--transparent` and both other engines do not use the cache.
- A page that draws random numbers or the clock without a seed can differ between a kept and a new part.

`work/` is ignored by git, so the cache is too.

## Rendering on several computers

A `motion.json` film can be drawn in parts. The kit only reads and writes local files, so you move the parts yourself.

```bash
reels render work/projects/demo --part 1/2    # on the first computer
reels render work/projects/demo --part 2/2    # on the second one
reels join work/projects/demo/out/parts       # where every part was copied
```

Each part is a video without sound and a JSON description. `reels join` adds the sound, encodes the film with the settings of the parts and runs the checks of `reels render`. It refuses parts of another project version, other settings or `--set` values, another kit or Playwright version and a damaged file, and it names the missing parts. Parts from different browser versions need `--allow-browser-mix`.

Every computer needs the same files in the project, in `work/assets/` and in `allow_folders`, byte for byte, so set git to keep line endings, and the same fonts of the system. The joined film is the film of one computer when the page draws the same picture every time. A browser can make tiny differences at edges between two runs, also on one computer, which `reels verify` allows too.

In a CI matrix each job draws one part and one more job joins them:

```yaml
jobs:
  part:
    strategy:
      matrix:
        part: [1, 2, 3]
    steps:
      - run: reels render work/projects/demo --part ${{ matrix.part }}/3 --out parts
      - uses: actions/upload-artifact@v4
        with: { name: "part-${{ matrix.part }}", path: parts }
  join:
    needs: part
    steps:
      - uses: actions/download-artifact@v4
        with: { pattern: "part-*", merge-multiple: true, path: parts }
      - run: reels join parts --project work/projects/demo
```

The project lives in `work/`, which git ignores, so a CI job has to fetch it from your own private storage. Uploading it anywhere is your decision.

## Encoding with the graphics card

`--encoder auto|cpu|nvenc|qsv|amf|videotoolbox` chooses who encodes H.264 in the final step.
`auto` never takes `videotoolbox`, because it does not give the same file every time.

- `auto`, the default, uses a card for a whole film at `--quality draft` only. `standard` and `master` keep `libx264`, which gives a better picture at the same size. A preview with `--from` or `--to` keeps it too: it is too short to gain time, and a draft of the card can look softer. `--encoder` with a name uses the card for a preview as well.
- Every encoder is first tried with a short clip, because `ffmpeg` also lists encoders whose card or driver is missing. A named encoder that fails is replaced by `libx264` with a warning.
- `hevc` and `av1` stay on the processor. `reels join` and the fitting of `--max-size` use `libx264`.
- The colour filter is the same, so the BT.709 tags do not change.

`reels doctor` shows the encoders that work. Only the encoding gets faster, the drawing of the frames does not.

Encoding a 10 s test picture with draft settings on one Windows computer with an NVIDIA and an AMD chip (December 2026):

| Size | `libx264` | `nvenc` | `amf` | File size with `libx264`, `nvenc`, `amf` |
|---|---|---|---|---|
| 1080p | 2.0 s | 2.0 s | 2.0 s | 3.6, 11.8, 10.1 MB |
| 4K | 5.4 s | 2.7 s | 4.7 s | 27.5, 54.9, 59.6 MB |

A card helps mainly at 4K and makes larger files. `qsv` and `videotoolbox` were not measured.

## Measuring this computer

`reels bench` draws a built-in film of 192 frames at 720p with 4, 8, 2 and 1 browsers, in `standard` and `draft`
quality, and prints frames per second and the highest memory use. It recommends the fewest workers that reach 95% of
the fastest speed. No run starts that is expected to pass `--budget` seconds (105), and the runs left out are named,
so a slow computer gets fewer numbers. Choose your own with `--workers 2,6` and `--quality standard`.

The result goes to `work/bench/<time>.json`. `reels bench --compare old.json` shows the change in percent for the
pairs of quality and workers that both runs measured. One run of each pair is noisy: a difference of about 10% can
appear without any change.

Memory is the sum of this process and everything it started. Memory that processes share is counted in each, so the
number is higher than what the computer really gives up.
