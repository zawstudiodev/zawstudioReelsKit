---
name: reel-audio-description
description: >-
  Writes short and neutral audio description for a finished reel, for viewers who cannot see it. Use when the user says
  "audio description", "describe the video for blind people" or "audiodeskrypcja".
---

# Audio description

Say what a viewer must see to understand the film, and nothing more.

## Steps

1. `reels frames work/projects/<slug>` and watch the film. List what the sound alone does not tell.
2. `reels describe work/projects/<slug> --propose` shows where a sentence fits and how many words it can have. Add
   `--speech <file>` for a voice that the command does not know, and `--no-speech` only when nobody speaks.
3. Write `data/description.json`. The user approves the sentences.
4. The user records each sentence, gives the recordings, or asks for a preset voice of the local speech model with
   `--voice-model <folder>`. Do not imitate the voice of a real person.
5. `reels describe work/projects/<slug>` and fix every warning by shortening or moving a sentence.
6. Listen to the whole described film. Say that a blind viewer has not tried it, unless one has.

## How to write

- Present tense, one short sentence, the most important thing first: "A woman opens a shop door."
- Say what is visible, not what it means: "She smiles", not "She is happy with the service".
- No praise, no advertising words and no guesses about age, origin, health or gender that the film does not state.
- Read text on the screen as it stands, especially prices, dates, addresses and the last call to action.
- Name a person or product only when the film or the user names it.
- Use the same word for the same thing every time. Do not describe what can be heard.
- Describe in the language of the film. Start a little before the thing appears rather than after it is gone.
