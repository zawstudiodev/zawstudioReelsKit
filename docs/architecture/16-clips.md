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
