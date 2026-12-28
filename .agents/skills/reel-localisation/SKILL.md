---
name: reel-localisation
description: >-
  Makes a second language version of a finished reel: scene texts, captions, voice, cover, post text, currency, dates and
  units. Has rules for Polish. Use when the user says "English version", "translate the reel", "wersja po polsku" or
  "localise".
---

# A second language version

Translate the meaning, not the words. The new version is its own project, so the first one stays as it is.

## Before you start

- Ask for the language and the country, for example English for the UK or for the US. They differ in dates, units and spelling.
- Ask how to address the viewer, when the brief does not say it.
- Never translate or change names of brands, products, places of business or people.
- Never invent a price, an exchange rate or a number. A price in another currency comes from the user. Without it keep the first currency.

## Steps

1. `reels copy work/projects/<slug> <slug>-en` makes the new project without renders and results.
2. List every text of the film before you change one, as a table with the columns `where`, `source`, `translation` and `decision`:
   - `data/film.json`: `text` of every scene, and `file` under `captions`, which must point into the new project
   - an animated film: texts in `film/*.js` and `film/index.html`, and `params` in `data/motion.json`
   - `data/captions.json`, `lines` in `data/reel.json`, `brief.md`
   - `publish.md` and `publish.<platform>.md`
   - words that stand inside pictures or recordings: the user decides what to do with them
3. Translate in the table. Keep one idea for each scene and caption. When the text grows, shorten it instead of making it smaller.
4. **Voice.** A spoken track in the first language needs a new recording or captions that carry the meaning. Ask which one. Do
   not create a voice of a real person. After a new recording run `reels captions <project> --from-audio <file> --language en`
   and correct the result, see `reel-captions`.
5. Write the texts into the files of the new project.
6. **Fit before render.** Run `reels check <project>`, for an animated film with `--deep`, and fix every line that it names:
   text outside the safe area, captions that are too wide or too short to read, characters that the font does not have.
   `reels check <project> --ratio all` checks the other shapes.
7. `reels frames <project>` and look at every scene: line breaks, clipped letters, a line with one short word.
8. **Cover.** `reels cover <project> --at <second>` from the new version. Never reuse a cover with words of the first language.
9. **Post text.** Write it again with `reel-publish-copy`. Hashtags are chosen for the new audience, not translated one by one.

## Numbers, money, dates and units

| What | Polish | English |
|---|---|---|
| decimal and thousands | `2,5` and `12 500` | `2.5` and `12,500` |
| money | `49 zł`, `49,99 zł` | `£49`, `$49.99`, `49 PLN` when the price stays in złoty |
| date | `28 grudnia 2026`, `28.12.2026` | `28 December 2026` (UK), `December 28, 2026` (US) |
| time | `18:00` | `18:00` (UK), `6 pm` (US) |
| percent and units | `20%`, `5 km`, `30 s` | `20%`, `5 km`, `30 s`; miles and pounds only for a US or UK audience that expects them |

## Polish

- A one-letter word (`a`, `i`, `o`, `u`, `w`, `z`) never ends a line. Move the line break before it.
- Quotation marks are `„tak”`, not `"tak"`.
- Numbers, money and dates as in the table. The currency stands after the number.
- Choose one form of address for the whole film and post: `ty`, `Ty` in a letter-like text, `Pan/Pani`, or the plural `wy`.
  Verbs in the past tense and adjectives show gender, so write sentences that fit every viewer.
- Names keep their spelling. Inflect them only when the owner of the name does so.

## Report and last check

Show the table. Mark every line in `decision` that needs one: a pun, an idiom, a rhyme, a price, a legal text, a gendered form,
a text that had to lose information. A native speaker of the language is the last check before publication. Say so in the report
and do not call the version finished before it.
