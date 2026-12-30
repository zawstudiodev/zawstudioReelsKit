# Accessibility of the example films

A report made with the [accessibility review skill](../.agents/skills/reel-accessibility-review/SKILL.md) on 2026-12-29,
on Windows, on draft renders (720p). It holds only what a tool measured. Nobody watched or listened to the films for it, so
the points that need a person stay open. It is not a statement that any film complies with a law or a standard.

| Film | Contrast | Flashes | Captions: times and reading time | Result |
| --- | --- | --- | --- | --- |
| `text-film` | 10 texts pass | passes | 5 pass | needs a decision |
| `animated-film` | 13 texts pass | passes | 5 pass | needs a decision |
| `audio-bars` | 2 texts pass after the fix below | passes | 2 pass | needs a decision |
| `logo-draw` | no text to measure | passes | no `data/captions.json` | needs a decision |
| `gsap-film`, `anime-film`, `three-film` | not measured | not measured | not measured | needs a decision |
| `remotion-film` | not measured | not measured | not measured | needs a decision |

## Found and fixed

`audio-bars` showed its captions in black on `#14121F`, a contrast of 1.1:1 where 4.5:1 is needed. The captions are now white.

## Not measured

- `gsap-film`, `anime-film` and `three-film` need a library in `film/vendor/`, which the repository does not hold.
- `remotion-film` needs npm packages.
- Words were not spell checked, because hunspell was not installed.

## Open for a person

- Whether the captions carry every important sound, and whether someone who cannot see can follow each film.
- Alternative text for the post: the examples have no `alt.md`.
- Whether any meaning is carried by color alone.
- `logo-draw` has no captions. Decide whether its sound says anything that a text must repeat.
