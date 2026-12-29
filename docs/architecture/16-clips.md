# Own clips

What a clip of `film.json` can do besides filling its scene. All of it needs `ffmpeg`.

## Speed ramps and slow motion

`speed` is a number, or points of a ramp as `[second of the scene, speed]`, from 0.1 to 8:

```json
{"file": "work/assets/video/jump.mp4", "from_s": 3, "volume": 1, "speed": [[0, 1], [1.2, 4], [2.0, 0.5]]}
```

The speed changes evenly between two points, so there is no jump, and stays the same before the first and after the last one. Slow motion shows the real frames of 50 or 60 fps footage first. When the video has too few, `minterpolate` makes frames in between, which is slow and can bend fast movement; `reels check` names the lowest speed that works without them.

The sound keeps its pitch (`atempo`) while the speed is constant and is silent while it changes. A `speed` on the `clip()` of an animated film is a constant number only.
