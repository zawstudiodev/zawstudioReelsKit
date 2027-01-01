# Accessibility of the example films

A report made with the [accessibility review skill](../.agents/skills/reel-accessibility-review/SKILL.md) on 2026-12-31,
on Windows, on draft renders (720p). It holds only what a tool measured. Nobody listened to the films or judged them for
it, so the points that need a person stay open. It is not a statement that any film complies with a law or a standard.

| Film | Contrast | Flashes | Captions: times and reading time | Safe area | Result |
| --- | --- | --- | --- | --- | --- |
| `text-film` | 10 texts pass | passes | 5 pass | margins pass `reels check` | needs a decision |
| `animated-film` | 13 texts pass | passes | 5 pass | passes | needs a decision |
| `audio-bars` | 2 texts pass after the fix below | passes | 2 pass | passes | needs a decision |
| `logo-draw` | no text to measure | passes | no `data/captions.json` | no text to measure | needs a decision |
| `reaction-film` | 2 texts pass | passes | no `data/captions.json` | passes | needs a decision |
| `gsap-film` | 1 text passes | passes | no `data/captions.json` | passes | needs a decision |
| `anime-film` | 1 text passes | passes | no `data/captions.json` | passes | needs a decision |
| `three-film` | 1 text passes | passes | no `data/captions.json` | passes | needs a decision |
| `remotion-film` | not measured | not measured | not measured | not measured | needs a decision |

`gsap-film`, `anime-film` and `three-film` were rendered from a copy of `examples/` with GSAP 3.15.1, anime.js 5.1.0 and
three.js 0.188.0 in `film/vendor/`, as their `brief.md` says.

## Found and fixed

`audio-bars` showed its captions in black on `#14121F`, a contrast of 1.1:1 where 4.5:1 is needed. The captions are now white.

## Not measured

- `remotion-film` needs npm packages, and its license accepted by the person who renders it.
- Words were not spell checked, because hunspell was not installed.

## Open for a person

- Whether the captions carry every important sound, and whether someone who cannot see can follow each film.
- Alternative text for the post: the examples have no `alt.md`.
- Whether any meaning is carried by color alone.
- Five films have no captions, as the table shows. Decide whether their sound says anything that a text must repeat.
