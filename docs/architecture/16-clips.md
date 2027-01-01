# Own clips

What a clip of `film.json` can do besides filling its scene. All of it needs `ffmpeg`.

## Speed ramps and slow motion

`speed` is a number, or points of a ramp as `[second of the scene, speed]`, from 0.1 to 8:

```json
{"file": "work/assets/video/jump.mp4", "from_s": 3, "volume": 1, "speed": [[0, 1], [1.2, 4], [2.0, 0.5]]}
```

The speed changes evenly between two points, so there is no jump, and stays the same before the first and after the last one. Slow motion shows the real frames of 50 or 60 fps footage first. When the video has too few, `minterpolate` makes frames in between, which is slow and can bend fast movement; `reels check` names the lowest speed that works without them.

The sound keeps its pitch (`atempo`) while the speed is constant and is silent while it changes. A `speed` on the `clip()` of an animated film is a constant number only.

## Color looks and matching

`lut` takes a `.cube` file, on one clip or at the top of `film.json` for every clip without its own one. An animated film takes it as `clip(stage, file, { lut: 'look.cube' })`. Only the video changes: texts, plates, logos and brand colors stay as they are. Keep LUT files in `work/assets/luts` with their license in the manifest, like fonts and music.

```sh
reels match work/assets/video/b.mp4 --to work/assets/video/a.mp4 --sheet work/previews/match.png --project work/projects/my-film
```

`match` measures both clips, shows a `grade` of exposure, contrast and white balance and, with `--project`, writes it to the clips of `film.json`. `--sheet` shows before, after and the target in one picture. The grade is limited, and it holds back where bright areas such as skin would turn white. It is a start for your eyes, not a color grading: check the sheet.

## Zoom in a screen recording

A whole computer screen is unreadable on a phone. `focus` moves a window over the clip that has the shape of its place:

```json
"clip": {"file": "work/assets/video/screen.mp4", "focus": [[0, 300, 200], [4.5, 1500, 800, 3], [9, 960, 540, 1]]}
```

A point is `[second, x, y, zoom]`: the second of the video, the pixel to look at and the zoom from 1 to 4, or 2 when it
is left out. The camera arrives at a point at its second, moves for up to 0.6 s before it and holds still otherwise.
The zoom 1 is the largest window of that shape. A window never leaves the picture, so near an edge the point is not in
its middle. `focus` needs the fit `cover`, follows `from_s` and `speed`, and takes at most 60 points.

In a 9:16 film a 1920×1080 recording gives a window about 608 pixels of the screen wide at the zoom 1, 405 at 1.5 and
304 at the default 2, and everything in it is shown 1.8, 2.7 and 3.6 times as large on a 1080 pixels wide film. What is
wider than the window is cut at the sides. Give such a point a smaller zoom. A line of text or a code block wider than
608 pixels does not fit at any zoom, so make the browser or editor window narrower before you record it.

The value can also be the path of a JSON file, so a click log can be corrected by hand:

```json
[{"time": 1.2, "x": 300, "y": 200}, {"time": 4.5, "x": 1500, "y": 800, "zoom": 3}]
```

This is the format of ReelsKit. Logs of screen recorders are not read directly: convert them to it. There is no search
for the cursor, no click ring, no larger cursor and no shadow. `clip()` of an animated film has no `focus`.

## Follow a person in a wide clip

A wide clip cut in the middle loses a person who moves to the side. With `"fit": "follow"` the window moves with them:

```json
"clip": {"file": "work/assets/video/talk.mp4", "fit": "follow", "reframe": "projects/demo/data/reframe.json"}
```

The path is a file that you can write and correct by hand. Each point is `[second of the video, x, y]`, the pixel in
the middle of the window. The camera moves evenly between two points, so two points with the same `x` hold it still:

```json
{"clips": {"work/assets/video/talk.mp4": [[0, 640, 400], [3, 640, 400], [5, 1300, 400]]}}
```

`reels reframe work/assets/video/talk.mp4 --project projects/demo` writes the path and sets `fit` and `reframe` in
`film.json`. It looks for faces 4 times a second with the Haar cascade of OpenCV (`reframe` extra), ignores small
movements and smooths the rest. At the moments it looks, the smoothed path is at most 12 % of the window width
from the face, also when the person speeds up. Writing it with few points can add 2 % of the width, and more when
that would still take over 120 points. A saved path stays unless you add `--replace`. When the clip shows two people, the
command stops and asks for `--person left` or `--person right`. The render reads only the file, so it is the same
every time.

The detector finds faces that look into the camera, not other objects, and can miss a face that turns away. Check the
result, for example with `reels frames`.

## Light copies for previews

A 4K clip is read again for every preview. For a clip whose shorter side has more than 1080 pixels, a draft render, a
render of a part and the frame sheets of the text engine read a light copy from `work/.cache/proxies`. It is made on
the first use and named by the SHA-256 of the clip, so a changed clip gets a new one. A render of the whole film in any
other quality, a single still and a cover always read the clip itself. An HDR or wide-gamut clip gets no copy, and
animated films do not use them.

`reels proxies` shows the size of the copies and `reels proxies --clear` removes them.

Measured once with a generated 4K, 60 fps, 92 MB H.264 clip in an 8 s film (Windows, other work on the computer):

| Preview | Clip itself | First time, with the copy made | Later |
|---|---|---|---|
| draft render | 11.0 s | 14.4 s | 8.4 s |
| 6 frames | 7.9 s | 5.8 s | 5.4 s |

Much of the rest is drawing and encoding the film, which a light copy does not change.

## Remove the background

A person can stand in front of an animated scene. `reels matte` writes a mask video next to the clip, white where the
picture stays: `me.mp4` gets `me.matte.mp4`. The clip itself is not changed.

```sh
reels matte work/assets/video/me.mp4 --key green
reels matte work/assets/video/me.mp4 --model u2net_human_seg
```

`--key` removes a screen of one color and needs only ffmpeg. `--model` needs the `matte` extra
([rembg](https://github.com/danielgatis/rembg), MIT) and downloads the model on its first use; the recording stays on
your computer. In an animated film, place the person over anything that is already on the stage:

```js
clip(stage, 'me.mp4', { matte: 'me.matte.mp4' });
```

A clip with `matte` cannot use `stabilize`. The text engine (`film.json`) has no `matte`. A green screen can leave a
green edge, because the colors of the picture are not corrected.

The mask gets an entry in the manifest of the clip, with the license of the clip and, for a model, the fields `model`,
`model_license` and `model_origin`. A clip without an entry has an unknown license: its mask is noted without one, in
the nearest `manifest.json` above it or in a new one in its `assets` folder. A clip outside both is not noted, and
`reels matte` says so. The licenses below are the ones of the repositories that published the models, checked
2026-12-29. They do not say which terms the training pictures have, so read them before commercial work.

| Model | License | Use |
|---|---|---|
| `u2net_human_seg`, `u2net`, `u2netp` | Apache-2.0 ([U-2-Net](https://github.com/xuebinqin/U-2-Net)) | allowed |
| `isnet-general-use` | Apache-2.0 ([DIS](https://github.com/xuebinqin/DIS)) | allowed |
| `birefnet-portrait` | MIT ([BiRefNet](https://github.com/ZhengPeng7/BiRefNet)) | allowed |
| `bria-rmbg` | Bria's own license, [RMBG-2.0](https://huggingface.co/briaai/RMBG-2.0) is non-commercial | refused |

Any other model is refused, because its license is not known.

## Boomerang

`"boomerang": 1.5` plays 1.5 seconds of the video from `from_s` forward, then backward, and again until the scene ends:

```json
"clip": { "file": "work/assets/video/jump.mp4", "from_s": 4, "boomerang": 1.5 }
```

The value is from 0.2 to 3 seconds. A constant `speed` changes how fast the video plays, and `boomerang` still counts
seconds of the film. The clip has no sound, so keep its `volume` at 0. A speed ramp and `focus` do not go with it.
ffmpeg keeps the pictures of the part in memory, about 400 MB for one second of a 1080x1920 film at 60 fps.
An animated film does not have this field.

## Black bars inside a clip

A recording that was exported before with black bars keeps them as part of its picture, so `cover` fills the frame with
black. `reels bars <clip>` finds them and prints the `crop` to add to the clip in `film.json`:

```json
"clip": { "file": "work/assets/video/old.mp4", "crop": [0, 138, 1920, 804] }
```

`crop` is x, y, width and height in pixels of the video as a player shows it. `fit`, `fill` and `speed` work on what is
left. `focus` and `reframe` count pixels of the whole picture, so they do not go with `crop`. The command reports only
black bars, not blurred or colored ones. It reads the whole video and writes nothing. In a film that is dark at its
edges from start to end, look at the result before you use it. An animated film does not have this field.
