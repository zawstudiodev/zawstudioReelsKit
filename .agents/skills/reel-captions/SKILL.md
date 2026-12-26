---
name: reel-captions
description: >-
  Prepares word-by-word highlighted captions for a reel from a voice-over or dialogue recording. Use when the user says
  "captions", "subtitles", "TikTok-style captions" or "highlight the words".
---

# Word captions

Text first, timing second. Captions are only as good as the text behind them.

## Steps

1. **Transcribe.** Turn the recording into text with word times, e.g. with Whisper. Treat the result as a draft.
2. **Correct the text** to match what was really said. Remove fillers such as "um", unless they matter for the rhythm.
3. **Pronunciation.** Write numbers, abbreviations and names the way they are spoken, e.g. "240" as "two hundred forty", so that the alignment works.
4. **Align.** Every word gets a start time. Check low-confidence words by hand.
5. **Split into blocks** of 1 to 3 words without breaking a question or a short sentence. A new speaker starts a new block.
   When several people speak, write who it is: `<v Anna>` before the text of a WebVTT cue, or `ANNA: ` in capital letters in
   an SRT file.
6. **Import and check.** Save the blocks as an SRT, WebVTT or ASS file and run `reels captions work/projects/<slug> <file>`.
   Word times are kept only from WebVTT, written as `First <00:00:01.250>words`. In the other formats use one word per
   caption for exact highlights. Remove lines that automatic captions repeat in the next block. Fix every `[FAIL]` in the
   file that you import. For a `[WARN]` about the reading time, give the caption more time or shorten the text. For
   missing characters, use a font that has them. Import again with `--replace`.
   When the recording was cut again, move the saved captions instead: `--shift -0.4 --from 12`, `--scale 0.96` or
   `--merge 0.8`. Show the user the table from `--dry-run` first.
7. **Show.** In an animated film use `captions(stage, list, { style: 'pop', accent: '#FF3B30' })` from `motion.js`, described
   in `docs/architecture/02-pipeline.md`. Choose one style for the whole film from the table below. Only for another look leave
   out `style` and write CSS for `.caption`, `.word` and `.word.spoken`. In a text film add `captions` with the path of the file
   to `film.json`. It shows whole captions without a highlight. When `reels check` names a caption that is too wide, put a line
   break in its text.
8. **Key words.** Run `reels captions work/projects/<slug> --suggest-keywords` and show the user the table. Mark the words they
   choose in `data/captions.json` as `*word*`, one or two in a caption, and leave captions without a clear key word alone.
   `--mark-keywords` marks all suggestions at once, only when the user wants all of them. For an emoji write `:fire:` and
   put a still `fire.svg` or `fire.png` in `assets/emoji/` of the project. Never take a picture without a license. Both marks
   work in animated films, a text film shows the plain text.
9. **Speakers.** The import gives each person a different color and prints how many captions everybody has. Compare it with the
   recording. In an animated film add the option `speakers: file.speakers`. For two people also set `"side": "left"` and
   `"side": "right"` in `speakers` of `data/captions.json`, because not every viewer can tell two colors apart. A new color
   must pass `reels check` without a `[WARN]`.
10. **Sounds.** Think of a viewer who cannot hear the film. Run `reels captions work/projects/<slug> --suggest-sounds`, listen to each place
    in the table and add the sounds that matter to the file that you import, in square brackets in a caption of their own:
    `[door slams]`. Show one for at least about a second, in a pause of the speech. A film with only music needs one caption,
    such as `[upbeat music]`. If you cannot listen, ask the user what the sounds are, and never guess. See the examples below.
11. **Style.** Keep captions off faces and inside the free height from `reel-safe-margins`. The apps cover the bottom 35%.
12. **Review sheet.** Show a few frames at key moments. Render the whole film only after approval.

## Styles

| Content | Style |
|---|---|
| calm film, interview, product, long sentences | `minimal` |
| song, rhyme, text to read along | `karaoke` |
| opening, short statements, fast cuts, up to 3 words in a caption | `pop` |
| tutorial, list, busy picture behind the text | `box` |
| command, message, quote, search | `typewriter` |

`karaoke`, `pop` and `box` follow single words, so they need word times or short captions. Take the accent from the brand.

## Sounds

| Good | Bad | Why |
|---|---|---|
| `[door slams]` | `[sound]`, `[loud noise]` | says what makes the sound |
| `[tense piano music]` | `[music]`, `[beautiful music]` | says the kind and the mood, without an opinion |
| `[Anna laughs]` | `[laughs]` when nobody sees who does it | names the person outside the picture |
| `[phone rings]` | `[Anna picks up the phone]` | describes the sound and not the picture |

Use small letters except for names, and the language of the captions. Leave out a sound that everybody understands from the picture.

## Report

- Words with low timing confidence.
- The key words you marked.
- Who speaks, with the color and side of each person, and the captions where you are not sure.
- The sounds you described, and the ones nobody could name.
- Any emoji you added and where its picture comes from. Use one or two per reel at most, only on key words.
