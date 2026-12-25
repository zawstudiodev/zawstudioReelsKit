# 03. Render engines

The project renders two kinds of films. `data/film.json` goes to a provider, `data/motion.json` goes to the `motion` engine.

## Provider interface

A provider turns a `FilmSpec` into an MP4. The interface is `RenderProvider` in `src/reelskit/film/providers.py`.

```python
class RenderProvider(Protocol):
    name: str
    setup: str

    def available(self) -> bool: ...

    def render(
        self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality, span: Span | None = None
    ) -> Path: ...

    def still(self, spec: FilmSpec, root: Path, frame: Span, out: Path, size: Size) -> Path: ...
```

`setup` tells the user how to install a missing program. `span` is a range of whole frames for `reels render --from --to`. The sound is cut at the same frames as the picture,
and its loudness is set for the whole film first, so a quiet part stays quiet in the preview. `still` saves one frame as PNG for `reels cover`, before any video compression.

All engines take their encoder settings from `delivery/encoding.py`: H.264 High, `yuv420p`, CRF and preset from the quality,
a bitrate cap from the size, a keyframe every two seconds with closed GOPs, 48 kHz audio and `+faststart`.
See [13-render-settings.md](13-render-settings.md).

All engines write the film through `replacing(out)` from `delivery/output.py`. It gives them a temporary name in the same folder and moves that file over `out` only when the render ends well,
so a failed or stopped render keeps the previous film.

The last picture filter is shared too. `video_filter` converts RGB to limited range BT.709 and writes the tags `bt709` and `tv` into the file,
so a hex color is the same color in every engine and in every player that reads the tags. Rounding to 8-bit YUV moves it by a few levels at most.
A cover from `film.json` keeps the exact hex value, because it never becomes YUV.

## `ffmpeg` (ready, tested)

- Background: the `color` filter. Every layer is drawn in RGB, because the drawing filters convert hex colors to YUV with BT.601.
- Text: `drawtext` with `textfile`, one filter per line. `alpha=clip((t-S)/F\,0\,1)` fades it in, unless the fade is not longer than one frame.
  `enable=gte(n\,A)*lt(n\,B)` limits its time, where A is the first frame at or after the start of the scene and B the first one at or after its end.
  Scenes that touch therefore never share a frame and leave none empty.
- Boxes and logo: `drawbox` and `overlay` with the time limits of their scene.
- Sound: your own track from `audio`, measured first and then brought to `audio_lufs`. Without it, two sine waves at 110 and 165 Hz.
- Positions and font sizes are multiplied by the output size, so text stays sharp in 4K.
- Fonts and texts are copied to a temporary folder, so a Windows drive colon cannot break the filter graph.

Without `ffmpeg` in PATH the command prints a clear error instead of a traceback.

## `motion` (ready, tested)

A separate engine in `src/reelskit/motion/`. The film is a page that exposes `window.film` with `duration`, `ready` and `seek(t)`.

```mermaid
flowchart LR
    page[Film page] --> workers[Several headless browsers]
    workers --> blur[Average of samples = motion blur]
    blur --> segments[Segments]
    score[score.py] --> wav[WAV at −14 LUFS]
    segments --> mp4[MP4]
    wav --> mp4
```

- A frame depends only on time, so segments are rendered in parallel and in any order.
- `duration` in `motion.json` sets the length. A page with another `duration` gives a warning before the first frame, see [one film length](02-pipeline.md#one-film-length).
- The animation library `motion/runtime/motion.js` is available to the page as `/@reelskit/motion.js`.
- `ready` is a promise that the film waits for before the first frame. When it does not finish within 30 s,
  the command stops and lists the requests that are still open. The same limit applies to loading the page.
- `reelskit.sound` provides synthesis, buses, sidechain, a limiter and loudness measurement.
- The browser draws the page at the output size, and still frames skip the inner blur samples.
- A file that the page cannot load stops the render, for example `cannot load missing.png (status 404)`.
  Files needed at the start stop it before the first frame, and files that a later scene asks for stop it at that moment. Only a missing `favicon.ico` is ignored.
- The file server binds to `127.0.0.1` and runs only during a render.
- Ctrl+C ends a render within five seconds: the workers stop, the browsers and `ffmpeg` of the render are closed, and the temporary files are removed. When one worker fails, the others stop too.
- It needs `ffmpeg`, `numpy`, `scipy`, `playwright` and Chromium.

### Video clips in the film

`clip(parent, file, { at, from, duration, speed })` plays a video inside an animated film, for example a phone recording on a tilted card.
A `<video>` element does not work here, because the browser decides on its own when a new picture of it is ready.

```js
import { clip, createFilm, el } from 'motion';

const card = el(document.getElementById('stage'), 'div.card');
const play = clip(card, '../assets/demo.mp4', { at: 1.2, from: 3, duration: 4 });
createFilm({ duration: 6, scenes: [], always: play });
```

| Value | Meaning | Default |
|---|---|---|
| `parent` | element with a set size. The clip fills it like `object-fit: cover`, and CSS for `img.clip` can change that | |
| `file` | path from the folder of the film page, or from the repository root when it starts with `/` | |
| `at` | second of the film at which the clip appears. In a scene that passes `local`, it is counted from the start of the scene | `0` |
| `from` | second of the video file that is shown first | `0` |
| `duration` | how many seconds of the film the clip stays visible | as long as the film asks for it |
| `speed` | `0.5` is slow motion, `2` is twice as fast | `1` |

Create clips before `createFilm`, and call the returned function in `update` or `always`. It depends only on the time that it gets,
so `play(Math.min(t, 2))` freezes the picture after two seconds.

- **One picture per film frame.** The clip shows the picture that belongs to the start of the film frame, and all motion blur samples of this frame use it.
  The movement of the card is blurred, and two pictures of the video are never mixed.
- **Same frame every time.** Before the first frame the kit asks the page which moments it shows, cuts only those pictures with `ffmpeg`
  and waits until the right one is decoded before each screenshot. The number of workers does not change which picture is shown,
  and `reels cover` and `reels frames` show the same one as the render.
- **Rounding of the browser.** In a box that is not rotated or scaled, films made with different numbers of workers were identical to the byte in the tests.
  In a rotated or scaled box the graphics card can round a few pixels differently by one level of 255, with a clip or without one.
- **Phone recordings.** The rotation, a variable frame rate and HDR (HLG and PQ) are handled. HDR becomes standard color with white at 203 cd/m²,
  the HDR Reference White of [Report ITU-R BT.2408-9](https://www.itu.int/pub/R-REP-BT.2408), section 2.1 (checked 2026-12-25). This needs an `ffmpeg` with the `zscale` filter.
- **Disk.** The pictures are JPEG files of high quality (`-q:v 2`, full color resolution), scaled down until they just cover the film, and never up.
  A very detailed picture of 1080×1920 took 1.9 MB in a test, and 4.7 MB as PNG. So one second at 30 fps needs up to about 60 MB,
  and a landscape clip about three times as much, because the sides outside the film are kept.
  The kit counts one byte per pixel and stops before the cut when the disk has less free space.
- **Cache.** The pictures are in `.cache/clips/` of the project, and the kit removes them after the render, after an error and after Ctrl+C.
  Only a process that was killed leaves them behind. Then delete the folder `.cache`. It is ignored by git.
- **Formats.** MP4, MOV, WebM, MKV, AVI, MPEG-TS, MPEG-PS, FLV, WMV, OGV, MXF, DV and GIF. The content of the file decides, not its name.
  Playlists such as `.m3u8` and `.mpd` are refused, because they make `ffmpeg` open other files, also outside the project and on the network.
- **Clear errors.** A missing or damaged file, a clip that ends before the film stops showing it and a full disk stop the command before the first frame.
  The same happens when `--out` names a clip of the film, so a render never replaces a recording.
- The sound of the clip is not used. Add it to the soundtrack.

**Why not WebCodecs?** [WebCodecs](https://www.w3.org/TR/webcodecs/) could decode the exact frame in the page without files on the disk, for example with [Mediabunny](https://mediabunny.dev/guide/supported-formats-and-codecs).
But browsers do not have to support any codec, and the [Chromium of Playwright](https://playwright.dev/python/docs/browsers) has fewer of them than Google Chrome (checked 2026-12-25).
The kit needs `ffmpeg` anyway, and `ffmpeg` treats codecs, rotation and HDR the same way on every computer and needs no extra library in the page.

## `hyperframes` (optional, tested)

Renders films made with [HyperFrames](https://github.com/heygen-com/hyperframes) (HTML and GSAP). `data/film.json` only points to the page:

```json
{ "duration_s": 12, "composition": "work/projects/my-film/film/index.html" }
```

- **Setup:** Node.js 22.19 or newer, then `npm install -g hyperframes@0.10.63`. The kit never installs it for you, and the other engines work without it.
  HyperFrames keeps its own copy of Chrome and downloads it when it is missing. `reels doctor` shows whether the engine is ready.
- **License:** [Apache 2.0](https://github.com/heygen-com/hyperframes/blob/main/LICENSE), which allows this use. Checked on 2026-12-22 for version 0.10.63.
- **Layout:** the root element is 1080 × 1920. HyperFrames draws 4K itself; 720p is scaled down.
- **Encoding:** HyperFrames writes a nearly lossless file, and the kit encodes it with the settings of every other engine.
  The file is always SDR. An HDR clip in the page is converted to SDR by HyperFrames, so the colors around it stay the same.
- **Sound** comes from the `<audio>` elements of the page. A whole film is brought to `audio_lufs`. A preview keeps its own volume, because the rest of the film is unknown.
- **Length:** a composition longer than `duration_s` is cut there. A shorter one gives an error with both lengths.
- `scenes`, `logo` and `audio` are not used with a composition.
- Telemetry and update checks of HyperFrames are turned off during a render. It leaves a `.hyperframes` folder next to the page.

The live tests render a short film with it on every system in CI. On your computer they are skipped when HyperFrames is not installed.

## Adding a provider

1. Write the rendering in `src/reelskit/film/<name>.py` and a class in `providers.py` with `name`, `setup`, `available`, `render` and `still`.
   Take the encoder settings from `video_arguments` and write the film inside `with replacing(out) as target:`.
2. Add it to `PROVIDERS`.
3. Test at least `available` and the error for a missing program.
4. Describe it here and in a file in `changelog/`.
