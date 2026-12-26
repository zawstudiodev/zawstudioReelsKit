---
name: reel-podcast-clips
description: >-
  Finds the moments of a long conversation that work as short films, and cuts them without changing what the guest meant: a table
  with times, a title and a reason for each clip, then cut list, captions, frame and cover. Use when the user has a podcast,
  interview, webinar or live recording and wants clips, shorts or reels from it.
---

# Short clips from a conversation

Goal: a few clips that a stranger understands and that the guest would sign. A person chooses them, not a score.

## Ask first

| Question | Why |
|---|---|
| **Did the guest agree to short clips?** For which profiles, and do they see each clip first? | consent to a one-hour talk is not always consent to 20 seconds of it |
| **Where is the recording, and who owns its music?** | the opening music of a podcast often has a license for the podcast only |
| **What are the clips for?** reach, new listeners, one topic | it decides between two good moments |
| **How many, how long, for which app?** | the thought sets the length, and the app sets the limit |
| **What stays out?** names, prices, health, family, things said before the start | the guest often says "cut this" in the recording |

Without an answer about the guest you can work on the table and on drafts. Say in every report that the consent is missing.

## Steps

| Step | Result | Command | Needed |
|---|---|---|---|
| 1. Transcript | the words with their times | `reels captions <talk> --from-audio <recording>` | optional: a transcript with times from another program is enough |
| 2. Moments | the table below | none, you read the whole transcript | yes |
| 3. Choice | the numbers that a person picked | none | yes |
| 4. Cut list | `data/cuts.json` and `video/cut-01.mp4` | `reels cut <clip>` | yes |
| 5. Frame | the speaker fills a vertical picture | none, see "The frame" | optional |
| 6. Captions | checked words on the picture | `reels check <clip>`, `reels frames <clip> --at 1 4 --zones` | yes |
| 7. Cover | a still with a title | `reels cover <clip> --at 1.5 --grid` | optional |
| 8. Consent | an answer for each clip | `reels review <clip>`, `reels notes <clip> <file>` | the answer yes, the commands optional |

`<talk>` is a project that only holds the transcript, and it is never rendered. `<clip>` is one project for each chosen clip. [An
example](references/example-clips.md) shows the transcript, the table, the cut list and three clips that were refused.

### 1. Transcript

1. Put the recording in `work/assets/video/` and run `reels init <name>-talk`.
2. `reels doctor` says if the speech model can run. A missing model is a large download, so ask first, and add `--yes` only after
   the answer.
3. A conversation is longer than a film. So the command ends with one `[FAIL] … ends after the film` for each caption, and this is
   expected here. The captions are saved.
4. Move `data/captions.json` next to the recording and give it the same name: `talk.captions.json` for `talk.mp4`. An own `talk.srt`
   or `talk.vtt` works too. From now on every cut takes its captions along.
5. Correct names, numbers and unclear words there, with the recording. The table is built on these words.

The model does not know who speaks. Mark the speakers yourself, because a sentence of the host is not a sentence of the guest.

### 2. Moments

Read everything first and mark later: a guest often corrects at minute 50 what they said at minute 12. Then write the table.

| No. | From | To | Length | Title | Reason | Flag |
|---|---|---|---|---|---|---|
| 1 | 12:04.2 | 12:39.8 | 35.6 s | the question, or the thought in the words of the guest | why a stranger watches it to the end | what sounds different alone |

- **Reason** is a sentence about this moment: a story with a result, a rule to use today, an opinion with an argument, a surprise.
  "Interesting" is no reason, and a number of points is none either.
- **Order the table** by strength, and say which ones overlap. Offer fewer clips when there are no more good ones.
- **Show it before you cut.** The user picks the numbers, and changes titles and borders.

### 4. Cut list

1. `reels init <slug>`, then delete the sample film in this new folder: `data/motion.json` and `film/`.
2. Write the parts to `data/cuts.json`, times in seconds of the recording, and a `note` for every inner cut that says what was left
   out.
3. `reels cut <clip> --quality draft`. Listen to the start, the end and every join. Repeat without `--quality draft` when they are
   right.
4. Show the clip in `film.json` with `"volume": 1`, and set `duration_s` not longer than the clip.

### The frame

- `"fit": "contain"` shows the whole wide picture, and the question stands above it. This is right when both people matter, or when
  they talk at once.
- For one speaker crop the clip, for example `ffmpeg -i cut-01.mp4 -vf "crop=608:1080:1166:0" -c:a copy cut-01-guest.mp4` in
  `video/`. The third number is the left edge of the crop: read it from a frame. Name the new file in `film.json`, and repeat this
  after every new cut.
- Look at the frames: no face under a caption or a button, no half of a face at the edge, and the person in the picture is the one
  who speaks.

## A good clip

- **One thought.** When the title needs "and", there are two clips.
- **A clear start.** The first sentence is whole and says what it is about. "Yes, exactly" and "as I said" need the question: keep
  it in the clip, or write it on the screen in its own words.
- **An ending that is not cut.** It stops after the last word of a sentence, with a short pause. When the voice stays up, the
  thought goes on.
- **Borders in the pauses:** about 0.2 s before the first word and 0.3 s after the last one, and never inside a word.
- **No lost context.** Listen to two minutes before and after the moment, and search the transcript for the topic.

## Never change what the guest meant

- **Keep** "not", "if", "but", "maybe", "in my case", the condition, and the name of the person who is quoted.
- **Leave out only** pauses, noise, false starts, and a part of the same answer that adds nothing to the thought.
- **Never** join answers to different questions, change the order of sentences, or put another question before an answer.
- **A title is a sentence too.** It does not promise more than the guest said.
- **Flag every sentence that sounds different alone:** a joke or irony, a quote of somebody else, "for example" and "let's say", an
  answer that is corrected in the next sentence, a number without its condition, a claim about a third person, advice about health,
  law or money.
- A flagged sentence stays only with the sentence that explains it. When that makes the clip bad, drop the clip.

Before the table goes out, ask for every clip: **would the guest say "yes, this is what I meant"?** When you are not sure, write it
in the column "Flag".

## Consent

Render a draft with `reels render <clip> --quality draft`, make the page with `reels review <clip>`, and let the user send it to the
guest. Notes that come back are read with `reels notes`. Do not send anything yourself. A clip without an answer is not ready, also
when the talk is already public.

## Report

- the table with the chosen numbers, and why the others were left out
- every inner cut and what it removed, and every flag
- the consent for each clip: who, when, for which profiles
- unclear words of the transcript, and licenses that are missing in `reels credits <clip>`

Next: `reel-captions` and `reel-safe-margins` for the picture, `reel-quality-review`, then `reel-publish-copy` with the name of the
guest as they want it.
