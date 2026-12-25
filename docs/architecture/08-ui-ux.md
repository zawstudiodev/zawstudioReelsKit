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

## Browser

The project page in `site/` is static, without scripts or external fonts. There is no dashboard. Adding one needs a separate decision and a section here.

### Review page

`reels review` saves a page for a person who has no terminal: a client. Its template is in `src/reelskit/delivery/review/`, and
[02-pipeline.md](02-pipeline.md#review-page-for-a-client) describes what it holds.

1. **One file.** Film, style and script are inside. The page loads and sends nothing, and its Content Security Policy refuses requests, forms and any other script.
2. **The film comes first.** The scenes stand next to it and the field for a note is always close. On a phone everything stands in one column.
3. **A note belongs to a moment.** A click on a scene moves the film and the note. A note that you have started keeps its time while the film plays on.
4. **Nothing is lost quietly.** The page asks before it deletes a note and before it closes with unsaved notes.
5. **Everyone can use it.** Every action works with the keyboard and has a visible focus and a label. Colors follow the light or dark setting of the system,
   and no message depends on color alone.
