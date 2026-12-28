# Brief: gsap-film

- Goal: show a GSAP timeline that follows the time of the film
- Length: 4 seconds
- Materials: GSAP, which is not part of the kit
- Main idea in one sentence: `fromTimeline()` seeks a paused timeline to the time of each frame

## Before the first render

GSAP has its own [standard license](https://gsap.com/community/standard-license/), free of charge, which is not an open source license. Read it before you use it.

1. Download the package with `npm pack gsap` and unpack it.
2. Copy `index.js`, `gsap-core.js`, `CSSPlugin.js` and `SplitText.js` to `film/vendor/gsap/`.

| Seconds | Picture |
|---|---|
| 0 to 4 | the letters of a title rise one after another, then a line grows under them |
