---
name: reel-brief
description: >-
  Collects the brief before a reel is written: goal (reach, leads, portfolio), length, tone and the materials that
  already exist. Use at the start of every new reel project, when the user says "new reel", "reel idea" or "let's start a reel".
---

# Reel brief

Settle six things before any storyboard. Do not guess them and do not invent numbers or results.

## Questions

1. **What is the project about?** In plain words, without jargon.
2. **Goal:** reach (new viewers), leads (client enquiries) or portfolio (showing work).
3. **Length:** 15, 30 or 60 seconds. Use 30 when the user does not choose.
4. **Tone:** relaxed and funny, factual, or warm and personal.
5. **Materials:** finished footage, only ideas, or nothing yet.
6. **Kind and place:** e.g. brand ad, game, sport, screen recording or talking head, and where it will be published.

## Rules

- Never invent clients, reviews, numbers or results. Mark gaps as `[to be completed]`.
- Save the answers in `brief.md` in the project folder. `reels init <slug> --content brand --platform instagram` creates the template. `reels profiles` lists the choices.
- `reels init <slug> --ask` asks a person six short questions. As an agent, ask them in the chat and pass the answers as `--goal`, `--viewer`, `--message`, `--length`, `--platform` and `--action`, or as a JSON file with these keys in `--answers`.
- When the user answers only some questions, save what you know and ask about the rest.
- Summarize the brief in three sentences and wait for confirmation before moving to `reel-storyboard`.
