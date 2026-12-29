---
name: reel-podcast-clips
description: >-
  Finds short clips in a long podcast or interview and cuts the ones that a person chooses, without changing what was meant.
  Use when the user says "podcast clips", "cut this interview into reels", "find the best moments" or "klipy z podcastu".
---

# Podcast clips

A clip is worth posting when it says one thing and still means what the speaker meant.

## Before you start

- Ask who speaks in the recording and whether each guest agreed to short clips on the named platforms. Without that answer
  write `consent: [to be completed]` above the table and tell the user not to publish.
- Ask which topics or sentences the guest or the host does not want to see alone.

## Steps

1. **Project.** `reels init <name>`, then put the recording in `video/`.
2. **Transcript.** `reels captions work/projects/<slug> --from-audio work/projects/<slug>/video/<file> --language en` finds
   the words on this computer and saves `data/captions.json` with word times. It needs the speech model; a transcript from
   another program can be imported with `reels captions work/projects/<slug> <file.srt>`. Read it against the sound where
   names, numbers and negations stand. Then copy `data/captions.json` to `video/<file name>.captions.json`, next to the
   recording: every cut of it moves these captions to the times of the clip.
3. **Moments.** Read the whole transcript first. Then list five to ten moments:

   | No. | From | To | Title | Reason | Context before and after | Risk out of context |
   |---|---|---|---|---|---|---|

   Times are seconds of the recording. The title uses the words of the speaker. The reason says what a viewer gets from it.
4. **Choice.** A person chooses. Cut nothing before that, and do not score the moments with numbers that nobody can explain.
5. **Cut list.** Each chosen clip gets a project of its own: `reels copy <slug> <slug>-01`, with the recording in its
   `video/`. Write its parts to `data/cuts.json` and run `reels cut work/projects/<slug>-01`.
   Optional: `reels cut work/projects/<slug>-01 --remove-silence` proposes a list without long pauses. Read it before the
   next `reels cut`, because a pause can carry the meaning.
6. **Reframe.** In `data/film.json` use the clip with `"fit": "cover"` for a speaker in the middle. When that cuts off a
   face, a second speaker or text, use `"fit": "contain", "fill": "blur"`, which shows the whole
   picture. Look at `reels frames work/projects/<slug>-01`.
7. **Captions.** Follow [`reel-captions`](../reel-captions/SKILL.md). Name the speaker when more than one person talks.
8. **Cover.** Optional: `reels cover work/projects/<slug>-01 --suggest`, then `reels cover ... --at <seconds>`.
9. **Render.** Optional and only with the user's consent: `reels render work/projects/<slug>-01`, then
   [`reel-quality-review`](../reel-quality-review/SKILL.md). `reels kit` collects the files and publishes nothing.

## Rules for a good clip

- One thought. A second one is a second clip.
- It starts with a sentence that a new viewer understands: no "that", "he" or "as I said" without the thing it points to.
- It keeps the condition, the doubt, the question or the joke mark that changes the meaning. If the guest said "this works
  only when", the "only when" stays.
- It does not join halves of sentences into a sentence that nobody said.
- It ends after the thought ends, not in the middle of a word or a laugh that answers it.
- Mark every sentence that sounds different alone in the last column and show the words around it. When in doubt, leave the
  clip out or ask the guest.

## Rules

- Never publish, send or render without the user's consent.
- Never invent a quote, a name, a number or a title that the recording does not support.
