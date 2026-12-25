---
name: reel-loudness
description: >-
  Measures the loudness of a finished reel in LUFS with `reels loudness` and compares it with the -14 LUFS target. Use after
  the sound edit or before delivery, when the user mentions loudness, normalization, "too quiet" or "too loud".
---

# Loudness

The finished stereo file should have **−14 LUFS** with a tolerance of ±1 LU.

## Rules

- **Measure the file you deliver.** Mono saved on two channels is about 3 dB louder than the mono source, so measuring the source is not enough.
- **Do not measure a preview.** It may have a different soundtrack.
- **Speeding up a voice:** use the `atempo` filter in ffmpeg. Algorithms such as rubberband can dull the voice.
- **Effects must not cover speech.** Check intelligibility separately when the user asks for it.
- **Music must not cover speech.** For a text film with `voice` and `music`, `reels render` prints how far the voice is above the music. After a `[WARN]`, lower the `volume` of `music` or raise `duck_db`.

## Measuring

```sh
reels loudness work/projects/<slug>/out/<slug>.mp4
```

The command prints the measured value and whether it meets the target. It needs `ffmpeg` in PATH.

## Report

- The measured value and the target.
- Outside the tolerance, say whether the sound should be louder or quieter, and wait for approval before rendering again.
