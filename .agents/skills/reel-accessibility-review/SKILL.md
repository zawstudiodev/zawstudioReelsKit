---
name: reel-accessibility-review
description: >-
  Reviews a finished reel for viewers who cannot hear, cannot see well, read slowly or are sensitive to flashing light. Every
  point has a limit, a check, a fix and a source. Use when the user asks if a film is accessible, mentions WCAG, captions for
  deaf viewers, contrast or flashes, and before a film is published for a public body, a school or an audience of all ages.
---

# Accessibility review

Goal: show what a viewer would miss, with a number where a number exists. The end is a short report with one of three results.

This is help for the author. It is not an audit and not legal advice, and it never proves that a film meets a law or a standard.

## Before you start

1. The film needs a full render: `reels render work/projects/<slug>`. Ask the user first when there is none yet.
2. Read `brief.md` and the texts of the film, so that you know what the viewer has to understand.
3. WCAG 2.2 speaks about web pages. Here its limits are used for a film on a phone that is 360 px wide, so 3 px of the 1080 px frame are 1 px there.

## Part 1: what a tool measures

Run every command and copy its result to the report. Do not judge these points by eye.

| Point | Limit | Check | Fix | Source |
|---|---|---|---|---|
| Flashing light | at most 3 flashes in one second | `reels flashing work/projects/<slug>` | fewer, smaller, slower or weaker flashes; `--soften` offers a copy | [2.3.1, A][flash] |
| Captions | speech has captions with correct times | `reels captions work/projects/<slug>` | `reel-captions` | [1.2.2, A][captions] |
| Reading time | at most 20 characters per second, 17 in Polish; for children 17 and 13 | the same command for captions; for all texts that share the screen count the characters with spaces and divide by the seconds | longer scene, shorter text, or one text less | [English][en] and [Polish][pl] guides of Netflix |
| Contrast of text | 4.5:1, for large text 3:1 | the command below | darker or lighter color, or a box behind the text | [1.4.3, AA][contrast] |
| Contrast of a graphic that carries meaning | 3:1 against its neighbors | the command below | as above | [1.4.11, AA][graphics] |
| Place of the text | between x 130 and 950, away from the parts that the apps cover | `reels check work/projects/<slug> --deep`, then `reels frames work/projects/<slug> --zones` | `reel-safe-margins` | [guides of the platforms](../../../docs/research.md#6-zones-covered-by-the-apps) |
| Voice over music | the voice is at least 10 dB louder, better 20 dB | `reels render` prints it for a text film with `voice` and `music` | a higher `duck_db`, 18 gives 20 dB | [listening test][voice], [1.4.7, AAA][background] |

**Contrast:** large text has at least 72 px in the 1080 px frame, or 56 px when it is bold, which is 18 and 14 points on the phone. Take the two colors from `film.json` or the CSS.
Over a video or a gradient save the frame with `reels frames work/projects/<slug> --at 3.2` and read the color behind the text at its lightest and its darkest place.
Count the worst pair, also for words that are still gray before they are spoken. This prints the ratio, rounded down:

```sh
python -c "import sys; L=lambda c: sum(w*(v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4) for w,v in zip((0.2126,0.7152,0.0722),(x/255 for x in bytes.fromhex(c)))); a,b=sorted(map(L,sys.argv[1:])); print(int((b+0.05)/(a+0.05)*100)/100)" F3EAD7 14120F
```

The formula comes from the definitions of [contrast ratio][ratio] and [relative luminance][luminance]. A logo and pure decoration have no limit.

## Part 2: what a person judges

Watch the film once without sound, then listen to it once without the picture. Write what you noticed, and ask the user when the answer depends on the meaning.

| Question | Good enough when | Fix | Source |
|---|---|---|---|
| Do the captions say everything that matters? | the words are the spoken ones, a change of speaker is clear, a sound that carries meaning is named, such as `[phone rings]` | correct the caption file | [definition of captions][captions-term] |
| Does a person who cannot see the film learn the same? | the voice says what the picture shows, or the post has a text version with everything in order | write the text version and give it to the user for the post | [1.2.1][silent] for a film without sound, [1.2.3, A][description] and [1.2.5, AA][description-aa] for a film with it |
| Is color the only sign? | "the red one" also has a label, a number or a shape | add the second sign | [1.4.1, A][color] |
| Is a place or a sound the only instruction? | "tap below" also names what to tap | name the thing | [1.3.3, A][senses] |
| Do the cover and the pictures of the post have a description? | one sentence with the text and the point of the picture | write it for the user | [1.1.1, A][alt] |
| Can a person on a small phone read it? | the smallest text is clear on a sheet of frames at a width of 360 px per frame | larger text, fewer words | this is a rule of the kit, WCAG has no smallest size |

`reels` cannot answer these questions. Say who did, you or the user, and never mark one as passed because no tool complained.

## Report

Write it in the language of the user, at most one screen long:

1. **Result:** one of the three.
   - **Ready:** every limit of part 1 is met and no question of part 2 is open.
   - **Needs a fix:** a limit is missed or a question has the answer no. Name the time, the measured value and the change.
   - **Needs a decision:** nothing is missed, but a person has to choose or confirm something. Write the question.
2. **Table:** point, measured value, limit, result. A point that does not apply gets the reason, for example "nobody speaks".
3. **Not checked:** what you could not measure, hear or see.

With several results, the film has the worst one: a fix before a decision, a decision before ready.
[The report for the two example films](../../../docs/accessibility-review.md) shows the form.

## Rules

- Never write that a film "is accessible", "conforms to WCAG" or meets a law. Write which points passed and on which day.
- Do not change the film during the review. List the fixes, and make them after the user agrees.
- After a fix render again and repeat the check of that point. A softened copy also needs a new look at its contrast.
- For a legal duty, such as the rules for public bodies, the user needs a specialist.

The limits were read on 2026-12-26.

[flash]: https://www.w3.org/TR/WCAG22/#three-flashes-or-below-threshold
[captions]: https://www.w3.org/TR/WCAG22/#captions-prerecorded
[captions-term]: https://www.w3.org/TR/WCAG22/#dfn-captions
[en]: https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide
[pl]: https://partnerhelp.netflixstudios.com/hc/en-us/articles/216787928-Polish-Timed-Text-Style-Guide
[contrast]: https://www.w3.org/TR/WCAG22/#contrast-minimum
[graphics]: https://www.w3.org/TR/WCAG22/#non-text-contrast
[ratio]: https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio
[luminance]: https://www.w3.org/TR/WCAG22/#dfn-relative-luminance
[voice]: https://cris.fau.de/publications/234640600
[background]: https://www.w3.org/TR/WCAG22/#low-or-no-background-audio
[silent]: https://www.w3.org/TR/WCAG22/#audio-only-and-video-only-prerecorded
[description]: https://www.w3.org/TR/WCAG22/#audio-description-or-media-alternative-prerecorded
[description-aa]: https://www.w3.org/TR/WCAG22/#audio-description-prerecorded
[color]: https://www.w3.org/TR/WCAG22/#use-of-color
[senses]: https://www.w3.org/TR/WCAG22/#sensory-characteristics
[alt]: https://www.w3.org/TR/WCAG22/#non-text-content
