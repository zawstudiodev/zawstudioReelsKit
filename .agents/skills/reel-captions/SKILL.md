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
6. **Style.** Keep captions off faces and above the bottom 20% of the frame, which the platform interface covers.
7. **Review sheet.** Show a few frames at key moments. Render the whole film only after approval.

## Report

- Words with low timing confidence.
- Any emoji you added. Use one or two per reel at most, only on key words.
