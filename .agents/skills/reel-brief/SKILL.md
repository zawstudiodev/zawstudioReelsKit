---
name: reel-brief
description: >-
  Collects the brief before a reel is written: goal (reach, leads, portfolio), viewer, length, tone and the materials that
  already exist. Use at the start of every new reel project, when the user says "new reel", "reel idea" or "let's start a reel".
---

# Reel brief

Settle eight things before any storyboard. Do not guess them and do not invent numbers or results.

## Questions

1. **What is the project about?** In plain words, without jargon, and with one main message.
2. **Goal:** reach (new viewers), leads (client enquiries) or portfolio (showing work).
3. **Viewer:** who the film is for and what they know already.
4. **Next step:** what the viewer should do after the film, e.g. write, book a visit or follow. One thing, not three.
5. **Length:** 15, 30 or 60 seconds. Use 30 when the user does not choose.
6. **Tone:** relaxed and funny, factual, or warm and personal.
7. **Materials:** finished footage, only ideas, or nothing yet.
8. **Kind and place:** e.g. brand ad, game, sport, screen recording or talking head, and where it will be published.

## Rules

- Never invent clients, reviews, numbers or results. Mark gaps as `[to be completed]`.
- Save the answers in `brief.md` in the project folder. `reels init <slug> --content brand` creates it, and `reels profiles` lists the choices. Pass what the user has said with `--goal`, `--viewer`, `--message`, `--length`, `--platform` and `--next`, or in a JSON file with `--brief`. `--ask` is for a person in a terminal.
- For texts with quotes use the JSON file, because every shell reads quotes in its own way. Add tone and materials to `brief.md` by hand.
- When the user answers only some questions, save what you know and ask about the rest.
- Summarize the brief in three sentences and wait for confirmation before moving to `reel-storyboard`.
