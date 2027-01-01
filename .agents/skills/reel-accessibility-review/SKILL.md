---
name: reel-accessibility-review
description: >-
  Checks a film and its post for accessibility: captions, contrast, flashes, reading time, sound description and alternative
  text. Use before a film is published and when the user asks whether people who cannot hear or see it well can follow it.
---

# Accessibility review

Goal: list what stops a viewer from following the film, with a limit, a source and a fix for each point.
This is help for the author. It is not an audit or legal advice: never say that a film complies with a law or a standard,
or that it is safe for everyone.

## Before you start

Read `data/` and `brief.md` of the project. Measurements need a finished film in `out/`. If there is none, ask before you
render. Change files of the project only when the user agrees. Publish nothing.

## Measured by a tool

| Point | Limit | Command | Fix | Source |
| --- | --- | --- | --- | --- |
| Contrast of text | 4.5:1, or 3:1 for text of 72 px or more, which the kit counts as large | `reels contrast <project>` | change the color or put a plate behind the text | [WCAG 1.4.3][contrast] |
| Flashes | no more than 3 flashes in one second over a large area | `reels flashing <project>` | slow the change, make the area smaller or the change weaker | [WCAG 2.3.1][flashes] |
| Reading time | 20 characters a second, 17 in Polish | `reels captions <project>` | shorten the text or show it longer | Netflix [English][netflix-en] and [Polish][netflix-pl] style guides |
| Text under the app interface | inside the safe area of the kit | `reels check <project> --deep`, `reels frames <project> --zones` | move the text | the [covered zones of the apps][zones], not an accessibility standard |

Contrast and `check --deep` see only text that the browser can measure. Text in a canvas, a picture or a video is judged by eye.
`reels spell <project>` finds misprints, which matter to screen readers, but it needs hunspell for words.

## Judged by a person

| Point | Question | Help | Fix | Source |
| --- | --- | --- | --- | --- |
| Captions | Is every spoken word and every important sound in the captions, at the right moment? | `reels captions <project>` checks only times and reading time | write or correct `data/captions.json` | [WCAG 1.2.2][captions] |
| Sound description | Can someone who cannot see follow the film from its sound alone? | `reels describe <project> --propose` lists the pauses with room for one | add a description, or say what happens in the voice | [WCAG 1.2.5][description] |
| Film without sound or speech | Does a text tell what the picture shows? | `alt.md` in the project | write it | [WCAG 1.2.1][media-only] |
| Alternative text | Does the text of the post say what the cover and the film show, and nothing that they do not? | `alt.md`, see `reel-publish-copy` | rewrite it | [WCAG 1.1.1][non-text] |
| Color | Is any meaning carried by color alone? | look at `reels frames <project>` | add a word, a shape or a position | [WCAG 1.4.1][color] |
| Speech over music | Is every word easy to hear? | listen; `reels wave <project>` shows the loud places | lower the music; WCAG asks for 20 dB at its strictest level, AAA | [WCAG 1.4.7][background] |

## Report

End with one table: point, result, time in the film, and one of these words:

- **ready**: measured or judged, nothing to change;
- **needs a fix**: fails a limit, with the fix;
- **needs a decision**: only the user or a viewer can answer, or it was not checked. Say which.

A passed command is never proof for a point of the second table. Say plainly what you did not see or hear.
An example of the measured part: [accessibility of the example films](../../../docs/accessibility-examples.md).

[contrast]: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
[flashes]: https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html
[captions]: https://www.w3.org/WAI/WCAG22/Understanding/captions-prerecorded.html
[description]: https://www.w3.org/WAI/WCAG22/Understanding/audio-description-prerecorded.html
[media-only]: https://www.w3.org/WAI/WCAG22/Understanding/audio-only-and-video-only-prerecorded.html
[non-text]: https://www.w3.org/WAI/WCAG22/Understanding/non-text-content.html
[color]: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html
[background]: https://www.w3.org/WAI/WCAG22/Understanding/low-or-no-background-audio.html
[netflix-en]: https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
[zones]: ../../../docs/research.md#6-zones-covered-by-the-apps
[netflix-pl]: https://partnerhelp.netflixstudios.com/hc/en-us/articles/216787928-Polish-Timed-Text-Style-Guide
