---
name: reel-localisation
description: >-
  Makes a version of a finished reel in another language: texts in scenes, captions, voice, cover, post text, prices, dates and
  units, with rules for Polish. Use when the user asks to translate or localize a film, wants an English or Polish version, or
  has a film with translated captions and the old text still in the picture.
---

# Film in another language

Goal: a second film that reads as if it was made for its viewers, says the same as the first one, and has the same names in it.
The first film stays as it is.

## Ask first

| Question | Why |
|---|---|
| **Who watches it, and where?** "English" is not enough | a price, a date and a unit depend on the country and not on the language |
| **Which version?** captions only, texts and captions, or also a new voice | see the table below |
| **Which names stay?** brand, products, people, places, hashtags of the brand | they go to a list that nobody translates |
| **Which form of address?** in Polish `ty`, `Państwo` or `Pan` and `Pani` | one film has one form |
| **Is the offer the same there?** price, delivery, dates, conditions | only the owner knows |
| **Who is the native speaker** that reads the film before it is published? | without that person the film stays a draft |

| Version | What changes | Good for |
|---|---|---|
| captions only | captions, cover, post text | a recorded person speaks and there is no text in the picture |
| texts and captions | also every text in the scenes | films without a voice |
| new voice | also the reading, so the times of scenes and captions | a film where the voice explains what is on screen |

Start from a finished and approved film. Two languages that change at the same time drift apart.

## Steps

1. **Copy the whole project** without `out/` to a new folder next to it, for example `work/projects/mug-film-en`.
2. **Search the new folder for the name of the old one** and change every hit. The name stands in `slug` in `reel.json`, in `page` in
   `motion.json`, in the file of the captions in `film.json` and in `brief.md`. When one is left, the new film can show the old
   captions, and `reels check` still says `[OK]`.
3. **Collect every text in one table**, also the ones that are easy to forget:

   | Where | File |
   |---|---|
   | scenes | `film.json`, or `film/index.html` and `film.js` |
   | captions | `captions.json`, or the SRT file that you import |
   | text in pictures, clips and screen recordings | the picture itself: needs a new one, or a decision to leave it |
   | voice | the script of the reading, and `voice` in `film.json` |
   | cover, title, post text, hashtags, alternative text | `publish.md` and the frame of the cover |

4. **Translate the sense and not the words**, line by line in the table. [An example](references/example-texts.md) shows a Polish film
   with its English version.
5. **Mark every line** with `ok` or `decision`. A decision needs a person: a joke, a saying, a price, a legal text, a claim, a picture
   with text, a name that means something in the other language. Offer two versions and say what is lost.
6. **Put the texts in** and find what no longer fits, see below.
7. **Get the last check of a native speaker**, then render.

## Find what does not fit, before the render

[The shorter a text is, the more it can grow](https://www.w3.org/International/articles/article-text-size) in a translation
(checked on 2026-12-26). So look at short titles and buttons first.

| Command | What it finds |
|---|---|
| `reels check work/projects/<slug>` | in a text film: text outside of the margins, characters that the font does not have, texts and captions that overlap |
| `reels check work/projects/<slug> --deep` | in an animated film: text outside of the safe area |
| `reels captions work/projects/<slug> <file> --replace` | captions that nobody can read in their time: 20 characters per second, 17 in Polish |
| `reels frames work/projects/<slug> --zones` | nothing by itself: look at every scene for bad line breaks, text on a face, and the old language |
| `reels cover work/projects/<slug> --at 1.5 --grid` | the title of the cover in the profile grid |

Repair in this order: a shorter sentence, another line break, a longer scene, and a smaller font only at the end and in all scenes with
the same role. Never cut a condition of an offer to save space.

On an animated page only the captions are compared with the font. In its other texts look for letters in another shape, such as `ł`,
`ą` and `ż`.

## Prices, dates, numbers and units

- **Never convert a price yourself.** Leave the amount and write the currency so that a foreigner understands it: `149,50 zł` becomes
  `PLN 149.50`. Another amount comes only from the owner.
- **Write the month as a word.** `03/04` is March in one country and April in another.
- **A time and a date with a deadline** need the time zone when the viewers live in another one.
- **Convert units only when the viewers use other ones**, round as people speak, and write `about`. Never convert a size, dose or
  tolerance that someone will follow. The owner gives that number.
- **Every number stays the same** in both films. Compare them one by one at the end.

## Rules for Polish

Numbers and quotation marks follow the [Unicode data for Polish](https://www.unicode.org/cldr/charts/49/summary/pl.html), version 49,
checked on 2026-12-26.

| What | Write | Not |
|---|---|---|
| decimal sign | `2,5 godziny` | `2.5 godziny` |
| large numbers | `1500`, `15 000` with a space that does not break | `15,000`, `15.000` |
| price | `149,50 zł`, `149 zł` | `zł149.50`, `PLN 149` in a text for Poles |
| percent | `20%` | `20 %` |
| date | `12 grudnia`, `12.12.2026` | `12 grudzień`, `12-go grudnia`, `12/12` |
| time | `18:30` | `6:30 PM` |
| quotation marks | `„tak”`, inside them `«tak»` | `"tak"`, `“tak”` |

- **One-letter words** (a, i, o, u, w, z) never end a line of a title. They [go to the next line](https://sjp.pwn.pl/zasady/Inne-uwagi-dotyczace-przenoszenia-wyrazow;629563.html)
  (checked on 2026-12-26). Text in a film is a title. In `film.json` you set the line break yourself with `\n`, and in a page write
  `w&nbsp;piecu`.
- **Form of address:** the brief says which one. `ty` and `Państwo` never meet in one film, also not in the captions and the post.
- **Do not guess who watches.** `zrobiłeś` speaks to men only. Write `zrób`, `masz` or `gotowe` instead.
- **Capital letters** only at the start of a sentence and in names. `Nowa Kolekcja Zimowa` is an English habit.
- **Names have endings in Polish.** When the owner wants the name unchanged, put a noun before it: `w pracowni Przykładowy Kubek`
  and not `w Przykładowym Kubku`.

## Names stay unchanged

Write the names in a list before you translate. A name keeps its letters, capitals and accents, also `ł` and `ż`, and it is never
translated, even when it means something. Explain it next to it when that helps: "Przykładowy Kubek, a pottery studio".

At the end search both projects for every name on the list. A name that stands in a line of the first film stands in the same line of the
second one, letter for letter.

## Voice

- A new reading needs a person who speaks the language well, or a synthetic voice that the user chose. Never copy the voice of the
  person from the first film without their written consent for this language.
- Read the text aloud with a clock before the recording. When it is longer than the scene, shorten the text and do not speed up
  the voice.
- After the recording, set the times of the scenes first and import new captions then. `--shift` and `--scale` do not help, because the
  sentences changed.

## A native speaker has the last word

Show the table, the sheet of frames and all lines with `decision`. Ask three questions: what sounds translated, what could be
misunderstood or offend, and is the form of address right. You cannot do this check yourself, also when you know the language well. Say so.

Write in the table who read it and when. **Until then the film is a draft:** do not render the final version and do not offer the post text.

## Report

- the finished table with the lines that a person decided
- what is different on purpose and why
- what stayed in the first language, for example text in a screen recording
- rights that end at a border: music and footage with a license for one country only

Next: `reel-quality-review`, then `reel-publish-copy` in the new language.
