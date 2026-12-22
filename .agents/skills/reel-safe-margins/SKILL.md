---
name: reel-safe-margins
description: >-
  Guards the safe area, 130 px from the left and right edges of a 1080 x 1920 frame, and checks the project with `reels check`.
  Use before every review sheet or render, and when the user mentions margins, cropping or text near the edge.
---

# Safe margins

## Rule

No graphic, text or caption may be closer than **130 px** to the left or right edge. The safe area runs from x 130 to 950.

Phones crop about 90 px on each side, so a label that starts 20 px from the edge is cut in half. 130 px adds a reserve.

## Checking

1. List the frame elements in `data/reel.json` under `elements` with `name`, `x` and `width` in pixels.
2. Run `reels check work/projects/<slug>`.
3. Fix every reported violation or explain the exception in `brief.md`.

## Exceptions

- Objects may leave the area for a moment during a camera move.
- Faces and hands in footage should stay inside where possible.

## Before the render

Look at the review sheet cropped by 90 px on each side. If something disappears or is cut, correct the layout.
