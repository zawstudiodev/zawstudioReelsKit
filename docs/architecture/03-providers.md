# 03. Render engines

The project renders two kinds of films. `data/film.json` goes to a provider, `data/motion.json` goes to the `motion` engine.

## Provider interface

A provider turns a `FilmSpec` into an MP4. The interface is `RenderProvider` in `src/reelskit/film/providers.py`.

```python
class RenderProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def render(self, spec: FilmSpec, root: Path, out: Path, size: Size, quality: Quality) -> Path: ...
```

Both engines take their encoder settings from `delivery/encoding.py`: H.264 High, `yuv420p`, CRF and preset from the quality,
a bitrate cap from the size, a keyframe every two seconds with closed GOPs, 48 kHz audio and `+faststart`.
See [13-render-settings.md](13-render-settings.md).

## `ffmpeg` (ready, tested)

- Background: the `color` filter.
- Text: `drawtext` with `textfile`, one filter per line. `alpha=clip((t-S)/F\,0\,1)` fades it in and `enable=between(t\,S\,E)` limits its time.
- Boxes and logo: `drawbox` and `overlay` with the time limits of their scene.
- Sound: two sine waves at 110 and 165 Hz with fades, and `loudnorm` to `audio_lufs`.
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
- The animation library `motion/runtime/motion.js` is available to the page as `/@reelskit/motion.js`.
- `reelskit.sound` provides synthesis, buses, sidechain, a limiter and loudness measurement.
- The browser draws the page at the output size, and still frames skip the inner blur samples.
- The file server binds to `127.0.0.1` and runs only during a render.
- It needs `ffmpeg`, `numpy`, `scipy`, `playwright` and Chromium.

## `hyperframes` (planned)

An HTML and GSAP renderer used by `szyman-reel-studio`, which pins version 0.10.46. Before writing the provider:

1. Check the current version and license in the official repository.
2. Find out whether it needs Node.js and a browser on the computer.
3. Add a smoke test with a short film.

## Adding a provider

1. Write a class in `src/reelskit/film/<name>.py` with `name`, `available` and `render`.
2. Add it to `PROVIDERS`.
3. Test at least `available` and the error for a missing program.
4. Describe it here and in the changelog.
