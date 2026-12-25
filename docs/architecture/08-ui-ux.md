# 08. Terminal UI and UX

The interface is the terminal, because the agent and the human work in the same place. The helpers are in `src/reelskit/cli/console.py`.

## Rules

1. **Text labels:** `[OK]`, `[FAIL]` and `[WARN]`. No emoji, because a Windows console may not show them.
   A warning asks a person to look at something and does not change the exit code.
2. **One message per line.** The result first, then the detail.
3. **An error says what to do.** A missing token names the variable to set.
4. **Failures and warnings go to standard error**, except for summaries such as `reels ci`.
5. **Machine output only where needed.** `reels events` prints JSON Lines.
6. **Exit codes:** `0` success, `1` a check failed, `2` wrong usage or a missing program, `130` stopped with Ctrl+C.
7. **Plain English** without jargon.

## Tables

`console.table(headers, rows)` aligns columns to the widest cell.

```text
Skill          Description
-------------  ------------------------------------------
reel-brief     Collects the brief before a reel is written
reel-loudness  Measures the loudness of a finished file
```

## Sample output

```text
[OK] configuration and margins are valid
[FAIL] scene 2: right edge at 980 px, maximum is 950 px
```

## Progress of a render

`reels render` shows its work in one line, and every engine uses the same one from `src/reelskit/progress.py`:

```text
Render: frames 182/360, 50%, 40.6 frames/s, 0:09 left
```

- **Stages:** `sound`, `frames`, `joining` and `checks`. A film shows only the stages that it needs, so a text film has no `joining` and a preview has no `checks`.
- **In a terminal** the line changes in place, at most ten times per second. Every other message stands above it, and nothing of it stays after the render, an error or Ctrl+C.
  A narrow window loses the speed first and then the number of frames.
  A window that takes no text for a while does not hold the render, for example an old Windows console while text is selected in it.
- **In a log** there is one plain line for every 10 percent, without control characters. A log is any output that is not a terminal, and also a terminal with `CI` set or with `TERM=dumb`.
  A reader may leave early: `reels render <project> | head -1` finishes the film and ends with 0.
- **The time left** covers the rest of the frames and the usual time of `joining`, but not the `checks`. It appears about four seconds after the first frame
  and uses the speed since that frame without the first quarter of the time, because a render starts slower.
  In a text film a box as large as the picture counts twice as much as the rest of a frame, so scenes with a full background are expected to take longer.
  It is an estimate: frames of an animated film that are harder to draw and other programs on the computer change it.
- There are no colors, so `NO_COLOR` needs no special case.

[Adding a provider](03-providers.md#adding-a-provider) shows how a new engine reports its frames.

## Browser

The project page in `site/` is static, without scripts or external fonts. There is no dashboard. Adding one needs a separate decision and a section here.
