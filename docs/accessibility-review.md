# Accessibility review of the example films

These two reports were made on 2026-12-26 with the skill [`reel-accessibility-review`](../.agents/skills/reel-accessibility-review/SKILL.md), which names the source of every limit.
They show the form of a report. They are not an audit, and they do not say that a film meets a law or conforms to WCAG.

Both films were rendered in full on Windows 11 with ffmpeg 8.0.1, and every command ran in the main folder of the repository.

## text-film

**Result: needs a fix.** Four of the five scenes show more text than a viewer can read in 2 seconds, and the film tells a person who cannot see it nothing.

| Point | Measured | Limit | Result |
|---|---|---|---|
| Flashing light | `reels flashing`: no large area flashes more than 3 times in one second | 3 flashes in one second | passed |
| Captions | nobody speaks; the 5 captions are additional text with correct times | speech has captions | does not apply |
| Reading time of the captions | `reels captions`: no warning | 20 characters per second | passed |
| Reading time of all texts | 27.5, 29.0, 28.5, 27.5 and 18.0 characters per second in the five scenes | 20 characters per second | **scenes 1 to 4 are too fast** |
| Contrast of text | 6.03:1 on coral, 12.17:1 on yellow, 15.63:1 on cream and on the dark background and in the captions | 4.5:1 | passed |
| Place of the text | `reels check` without a problem, all text lies in the free area of the sheet | x 130 to 950 | passed |
| Voice over music | no voice | 10 dB | does not apply |
| Other ways than sight | nothing is spoken, the only sound is a plain tone | voice or a text version | **missing** |
| Color as the only sign | the questions have numbers, and the colors only separate them | a second sign | passed |
| Smallest text | captions of 48 px, 16 px on the phone, clear at a width of 360 px | readable | passed |

Fixes:

1. Give each scene about 3 seconds, or show the caption only after the question was read. With 3 seconds the fastest scene has 19.3 characters per second.
2. Put the text version into the post:

   > Three checks before you post. It takes less than a minute. 1. Is the first second clear? Show the best part right away. 2. Can you read it with no sound? Captions like these help.
   > 3. Does it end with one next step? Save, follow or share. Then post it. Keep this list for later.

Not checked: nobody listened to the film, its sound was only measured.

## animated-film

**Result: needs a fix.** Three short scenes are slightly too fast, and the film needs a text version.

| Point | Measured | Limit | Result |
|---|---|---|---|
| Flashing light | `reels flashing`: no large area flashes more than 3 times in one second | 3 flashes in one second | passed |
| Captions | nobody speaks; the 5 captions are additional text with correct times | speech has captions | does not apply |
| Reading time of the captions | `reels captions`: no warning | 20 characters per second | passed |
| Reading time of all texts | 22.0, 23.5, 22.0, 16.0 and 20.3 characters per second in the five scenes | 20 characters per second | **scenes 1 to 3 are too fast**, scene 5 is at the limit |
| Contrast of text | 5.63:1 on blue, 6.03:1 on coral, 12.17:1 on yellow, 15.63:1 on cream and on the dark background; caption words that are not spoken yet have 5.32:1 | 4.5:1 | passed |
| Contrast of graphics | twelve dots on blue 4.38:1; the disc and the columns 2.59:1 | 3:1 when a graphic carries meaning | dots passed, **decision** for the disc and the columns |
| Place of the text | `reels check --deep`: no text stays outside the safe area for 0.5 s | x 130 to 950 | passed |
| Voice over music | no voice | 10 dB | does not apply |
| Other ways than sight | the music has the rhythm, but the texts are not spoken | voice or a text version | **missing** |
| Color as the only sign | every scene has a title | a second sign | passed |
| Smallest text | captions of 40 px, about 13 px on the phone, clear at a width of 360 px | readable | passed |

Fixes:

1. Shorten the captions of the first three scenes, for example to `Sound from frame one`, `Every cut lands on a bar` and `Twelve dots are noise`. The scenes then have 18.5, 19.0 and 19.5 characters per second.
   A longer scene would break the rule of this film that every cut lands on a bar.
2. Put the text version into the post:

   > Four rules of editing, shown to music. Start with a beat: a disc jumps on every beat, and the sound comes in on frame one. Cut on the bar: columns change their height, and every cut lands on a bar of music.
   > One idea per scene: twelve dots are only noise, so they join into one. Keep the edges free: apps cover the top and the bottom, so a card moves to the middle. Now make yours: copy it and change the words. The command on the screen is `reels init my-film`.

Decision for the author: do the jumping disc and the coral columns carry meaning? The titles and captions say the same in words, so this review treats them as decoration.
If they carry meaning, they need a darker color or an outline.

Not checked: nobody listened to the film, its sound was only measured.
